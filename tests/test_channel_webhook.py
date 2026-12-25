"""A staff channel webhook, end to end, through the composition.

The Slack example signs the request. The connection is made through the
channel store, so its webhook key is in tenant_routes and only its digest is
stored. A signed button press arrives by that key through
``ChannelService.receive_webhook``, approves the draft, and one simulated
reply is delivered. Then a replay, another organisation's key, a wrong secret
and a handshake.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.networks.x.adapters.simulator import FakeX
from kazsocial.modules.networks.x.ports import XAccountId, XPostRef
from kazsocial.modules.networks.x.services.mentions import XMentionService
from kazsocial.modules.profiles.services.profiles import add_module, apply_profile, load_registered
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from conftest import CheckedDrafts
from test_personal_path import _Rules, answer_model
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_CONTAINER = f"kazsocial-pg18-hook-{uuid4().hex[:10]}"
_REF = "secret://00000000-0000-7000-8000-0000000000e5"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000e6"
_TENANT = "00000000-0000-7000-8000-0000000000c1"
_WORKSPACE = "00000000-0000-7000-8000-0000000000c2"
_OTHER = "00000000-0000-7000-8000-0000000000c3"
_OTHER_WORKSPACE = "00000000-0000-7000-8000-0000000000c4"
_SLACK_SECRET = "not-a-real-signing-secret"


def _listen() -> SimpleNamespace:
    named = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    if named:
        return SimpleNamespace(admin=named, container=None, owned=False)
    password = "kazsocial-test-password"
    # A name of its own for each start: Docker may still be removing the last one.
    name = f"{_CONTAINER}-{uuid4().hex[:6]}"
    proc = subprocess.run(
        [
            "docker", "run", "-d", "--name", name, "--rm", "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or proc.stdout)[-500:])
    mapped = subprocess.run(
        ["docker", "port", name, "5432"], capture_output=True, text=True, check=False,
    )
    binding = mapped.stdout.strip().splitlines()[0]
    if not binding.startswith("127.0.0.1:"):
        raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
    port = binding.rsplit(":", 1)[1]
    admin = _conninfo("127.0.0.1", port, "postgres", "postgres", password)
    return SimpleNamespace(admin=admin, container=name, owned=True)


class _Entry:
    def __init__(self, name: str, value: str) -> None:
        self.name = name
        self.value = value


@pytest.fixture(scope="module")
def ready():
    from kazsocial import start
    from kazsocial.kernel import loader
    from kazsocial.modules.storage.adapters.postgres import PostgresMigrator

    root = Path(__file__).resolve().parents[1]
    folder = root / "examples" / "slack"
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    endpoints = (_Entry("slack.channel", "kazsocial_slack_channel"),)
    real = loader.find_modules

    def with_entry(root_path=loader.MODULES_ROOT, package=loader.MODULES_PACKAGE, eps=None):
        return real(root_path, package, endpoints if eps is None else eps)

    loader.find_modules = with_entry
    target = _listen()
    database = run(_wait_and_create(target.admin))
    vault = MemoryVault({_REF: database})
    migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
    try:
        started = run(start(migrator, migrator))
        app_password = "app-password-not-in-config"
        exists = run(migrator.fetch_text("select 1 from pg_roles where rolname = 'kazsocial_app'"))
        role = (
            f"alter role kazsocial_app password '{app_password}' nosuperuser nobypassrls"
            if exists == "1"
            else f"create role kazsocial_app login password '{app_password}' nosuperuser nobypassrls"
        )
        run(migrator.execute(role))
        run(migrator.execute("grant usage on schema public to kazsocial_app"))
        run(migrator.execute(
            "grant select, insert, update, delete on all tables in schema public to kazsocial_app"
        ))
        run(migrator.execute("grant execute on all functions in schema public to kazsocial_app"))
        vault._values[_APP_REF] = _as_role(database, "kazsocial_app", app_password)
        from kazsocial.modules.storage.adapters.postgres import PostgresDatabase

        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        yield SimpleNamespace(migrator=migrator, started=started, app=app, vault=vault)
    finally:
        loader.find_modules = real
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def test_a_slack_press_routes_approves_and_replies_once(ready) -> None:
    run(_scenario(ready))


def _ctx(tenant: str, workspace: str, trace: str) -> Context:
    from kazsocial.kernel.context import Actor, ActorKind
    from kazsocial.kernel.ids import TenantId

    return Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=trace, workspace_id=UUID(workspace),
        permissions=frozenset({"behaviour.manage"}),
    )


async def _value(ready, ctx, sql, params=()):
    return await ready.app.transaction(ctx, lambda session: session.fetch_value(sql, params))


async def _count(ready, ctx, table: str) -> int:
    return int(await _value(ready, ctx, f"select count(*) from {table}"))


def _signed(secret: str, body: bytes, timestamp: str) -> dict[str, str]:
    from kazsocial_slack_channel.checks import slack_signature

    return {
        "X-Slack-Signature": slack_signature(secret, timestamp, body),
        "X-Slack-Request-Timestamp": timestamp,
    }


def _slack_body(kind: str, user: str, channel: str, text: str, stamp: str) -> bytes:
    if kind == "button":
        return json.dumps({
            "type": "button", "user": user, "channel": channel, "value": text, "ts": stamp,
        }).encode()
    return json.dumps({
        "type": "message", "user": user, "channel": channel, "text": text, "ts": stamp,
    }).encode()


def _model(seen: list[bytes]):
    async def handle(reader, writer) -> None:
        asked = await answer_model(reader, writer)
        if asked is not None:  # ``seen`` counts drafting, not the content checks
            seen.append(asked)

    return handle


async def _serve(handler):
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def _worker_pass(ctx, host, flows) -> int:
    from kazsocial.modules.runtime.services.worker import RuntimeWorker

    return await RuntimeWorker(host, flows, organisations=(ctx,)).pass_once()


async def _organisations(ready) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'hookco', 'Hook Co', 'شركة', 'company'), "
        f"('{_OTHER}', 'otherco', 'Other Co', 'أخرى', 'company')"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'desk', 'Desk', 'المكتب'), "
        f"('{_OTHER_WORKSPACE}', '{_OTHER}', 'other', 'Other', 'آخر')"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules,
        ready.started.registries, _TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    stored = await ready.migrator.fetch_text(
        f"select kazsocial_tenant_settings_json('{_TENANT}'::uuid)::text"
    )

    def query(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        if "kazsocial_tenant_settings_json" not in sql:
            raise AssertionError(sql)
        return stored

    added: list[str] = []
    add_module(
        "slack.channel", profiles, ready.started.modules, ready.started.registries,
        _TENANT, added.append, query=query,
    )
    await ready.migrator.execute(added[0])


async def _member(ready, tenant: str, name: str, *, reviewer: bool) -> UUID:
    user, member, role = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{name}-{tenant[:8]}@madeup.test', '{name}-{tenant[:8]}@madeup.test', '{name}')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', '{name}')"
    )
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'reviewer-{str(role)[-8:]}', 'Reviewer', 'مراجع')"
    )
    if reviewer:
        await ready.migrator.execute(
            "insert into role_permissions (id, tenant_id, role_id, permission) values "
            f"('{new_id()}', '{tenant}', '{role}', 'approval.decide')"
        )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{tenant}', '{member}', '{role}', 'tenant')"
    )
    return UUID(str(member))


async def _scenario(ready) -> None:
    from kazsocial_slack_channel.simulator import SlackChannelSimulator

    await _organisations(ready)
    ctx = _ctx(_TENANT, _WORKSPACE, "hook")
    other = _ctx(_OTHER, _OTHER_WORKSPACE, "other")
    member = await _member(ready, _TENANT, "ada", reviewer=True)
    other_member = await _member(ready, _OTHER, "ben", reviewer=False)
    slack = SlackChannelSimulator()
    slack_server = await slack.serve()
    seen: list[bytes] = []
    model_server = await asyncio.start_server(_model(seen), "127.0.0.1", 0)
    try:
        slack_port = slack_server.sockets[0].getsockname()[1]
        model_port = model_server.sockets[0].getsockname()[1]
        await _walk(ready, ctx, other, member, other_member, slack, slack_port, model_port, seen)
    finally:
        slack_server.close()
        model_server.close()
        await slack_server.wait_closed()
        await model_server.wait_closed()


async def _walk(ready, ctx, other, member, other_member, slack, slack_port, model_port, seen) -> None:
    from kazsocial.composition import RuntimeNeeds, build_runtime

    http = PinnedHttpClient()
    rules = _Rules()
    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries, modules=ready.started.modules,
        secrets=ready.vault, models=OllamaProvider({
            "base_url": f"http://127.0.0.1:{model_port}", "model": "local", "http": http,
        }), policies=rules, moderation=rules, http=http, allow_private=True,
    ))
    runtime.flow._drafting = CheckedDrafts(runtime.flow._drafting)
    runtime.registry.channel("slack.channel").config["base_url"] = f"http://127.0.0.1:{slack_port}"
    network = runtime.registry.network("x.network")
    api = FakeX()
    network.config.update({
        "store": runtime.store, "api": api, "journal": runtime.journal, "flows": runtime.flows,
    })
    store = runtime.connections
    hook = new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_TENANT}', 'hook', 'channel')"
    )
    ready.vault._values[f"secret://{hook}"] = _SLACK_SECRET
    connection = await store.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="slack.channel", name="slack",
        adapter="slack.channel", workspace_id=UUID(_WORKSPACE),
        secret_refs={"webhook_secret": f"secret://{hook}"},
    ))
    key = connection.settings["webhook_key"]
    assert key, "the connection has no webhook key"
    digest = __import__("hashlib").sha256(key.encode()).hexdigest()
    assert await store.route(key) is not None
    stored = await ready.migrator.fetch_text(
        f"select coalesce(string_agg(key, ' '), '') from tenant_routes where tenant_id = '{_TENANT}'"
    )
    assert key not in stored and digest in stored, "the raw webhook key was stored"

    # A link code, typed to the bot in a direct chat, arrives by the route.
    desk = await runtime.directory.for_connection(ctx, connection)
    code = await desk.issue_code(ctx, member)
    body = _slack_body("message", "U1", "D1", code, "s2")
    answer = await runtime.channels.receive_webhook(
        key, _signed(_SLACK_SECRET, body, str(int(time.time()))), {}, body,
    )
    assert answer.status == 200
    assert await _count(ready, ctx, "channel_links") == 1

    # A mention opens a request and a card, sent to the linked member.
    await api.sim_seed_account(ctx, "madeup")
    started = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, started.state, "sim")
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Approve on Slack", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
        network_id="x.network",
    ))
    mentions = XMentionService(api, None, None, None, None, None, None, runtime.store)
    other_post = await api.sim_inject_post(ctx, "sam", "a company post")
    post = await api.sim_inject_mention(
        ctx, XAccountId(account.id), "dina", "please answer @madeup",
        in_reply_to=XPostRef(str(other_post.id)),
    )
    await mentions.poll(ctx, XAccountId(account.id))
    found = UUID(str(await _value(
        ready, ctx, "select id::text from conv_interactions where external_id = %s", (str(post.id),),
    )))
    await runtime.flow.run(ctx, found)
    assert await _count(ready, ctx, "conv_publications") == 0
    assert slack.cards, "the card did not reach the chat app"
    card = await _value(
        ready, ctx,
        "select id::text from channel_approval_cards where member_id = %s and status = 'pending'",
        (member,),
    )

    # The button press, signed, approves the draft, and one reply is delivered.
    press = _slack_body("button", "U1", "D1", f"approve:{card}", "s3")
    signed = _signed(_SLACK_SECRET, press, str(int(time.time())))
    answer = await runtime.channels.receive_webhook(key, signed, {}, press)
    assert answer.status == 200
    assert await _value(
        ready, ctx, "select status from channel_approval_cards where id = %s", (card,),
    ) == "accepted"
    await _worker_pass(ctx, runtime.host, runtime.flow)
    assert await _count(ready, ctx, "conv_publications") == 1
    decisions = await _count(ready, ctx, "approval_decisions")
    effects = await _count(ready, ctx, "effect_journal")

    # A replay does nothing.
    assert (await runtime.channels.receive_webhook(key, signed, {}, press)).status == 200
    await _worker_pass(ctx, runtime.host, runtime.flow)
    assert await _count(ready, ctx, "approval_decisions") == decisions
    assert await _count(ready, ctx, "effect_journal") == effects
    assert await _count(ready, ctx, "conv_publications") == 1

    # A wrong secret, a stale timestamp and an unknown key get the same refusal.
    wrong = _signed("not-the-secret", press, str(int(time.time())))
    stale = _signed(_SLACK_SECRET, press, str(int(time.time()) - 600))
    for headers, sent in ((wrong, press), (stale, press), (signed, b"{}")):
        refused = await runtime.channels.receive_webhook("not-the-key", headers, {}, sent)
        assert refused.status == 401
    assert (await runtime.channels.receive_webhook(key, wrong, {}, press)).status == 401
    assert (await runtime.channels.receive_webhook(key, stale, {}, press)).status == 401
    assert await _count(ready, ctx, "approval_decisions") == decisions

    # A handshake is answered as the platform's adapter answers it.
    challenge = json.dumps({"type": "url_verification", "challenge": "abc"}).encode()
    answer = await runtime.channels.receive_webhook(
        key, _signed(_SLACK_SECRET, challenge, str(int(time.time()))), {}, challenge,
    )
    assert answer.status == 200 and answer.body == b"abc"
    # A challenge in a body is signed like every other body: unsigned, or signed
    # by another key, it gets the one refusal and no echo.
    for headers in ({}, _signed("not-the-secret", challenge, str(int(time.time())))):
        refused = await runtime.channels.receive_webhook(key, headers, {}, challenge)
        assert refused.status == 401 and b"abc" not in refused.body

    # Organisation A's key never reaches organisation B, and B's key does not route.
    other_hook = new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{other_hook}', '{_OTHER}', 'hook', 'channel')"
    )
    other_connection = await store.create_connection(other, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="slack.channel", name="slack",
        adapter="slack.channel", workspace_id=UUID(_OTHER_WORKSPACE),
        secret_refs={"webhook_secret": f"secret://{other_hook}"},
    ))
    assert await store.route(key) is not None
    routed = await store.route(key)
    assert routed[0] == ctx.tenant_id
    assert await store.route(other_connection.settings["webhook_key"]) is None
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks

    links = PostgresChannelLinks({"database": ready.app})
    other_code = (await links.issue_code(
        other, other_member, "slack.channel", other_connection.id,
    )).code
    body = _slack_body("message", "U9", "D9", other_code, "s9")
    answer = await runtime.channels.receive_webhook(
        key, _signed(_SLACK_SECRET, body, str(int(time.time()))), {}, body,
    )
    assert answer.status == 200
    assert int(await _value(
        ready, other, "select count(*) from channel_links where verified_at is not null",
    )) == 0
