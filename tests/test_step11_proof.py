"""Bluesky and Slack through the runtime, beside the step 9 paths.

The built-in catalogue already declares a Slack channel stub, so
"src/kazmax contains no slack name" is false and must not be weakened
into a pass. This test asserts the runtime module, flows, governor,
effects, channels/services, the kernel and kazmax/__init__.py contain no
bluesky or slack name, as an identifier, a string or SQL. The examples'
option ids do not collide with any built-in id.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.errors import PolicyRefused
from kazmax.kernel.ids import TenantId, new_id
from kazmax.modules.agent.services.drafting import DraftingService
from kazmax.modules.channels.adapters.store_postgres import PostgresChannelLinks
from kazmax.modules.channels.ports import ChannelConnection
from kazmax.modules.channels.services.desk import ApprovalDesk
from kazmax.modules.conversations.adapters.postgres import PostgresConversationStore
from kazmax.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId,
)
from kazmax.modules.effects.adapters.effects import PostgresEffectJournal
from kazmax.modules.effects.services.service import EffectService
from kazmax.modules.flows.adapters.postgres import PostgresFlowStore
from kazmax.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazmax.modules.flows.services.loop import FlowService
from kazmax.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazmax.modules.governor.adapters.postgres import PostgresCircuitStore, PostgresDecisionLog
from kazmax.modules.governor.services.decide import Governor
from kazmax.modules.models.adapters.ollama import OllamaProvider
from kazmax.modules.networks.x.ports import XAccountId, XPostRef
from kazmax.modules.networks.x.services.mentions import XMentionService
from kazmax.modules.profiles.services.profiles import (
    add_module, apply_profile, examine, load_registered,
)
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.runtime.services.registry import build_registry
from kazmax.modules.security.adapters.http import PinnedHttpClient
from test_personal_path import _Rules
from test_runtime import example_names_in_the_core, example_option_collisions
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_CONTAINER = f"kazmax-pg18-proof-{uuid4().hex[:10]}"
_REF = "secret://00000000-0000-7000-8000-0000000000e3"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000e4"
_PERSONAL = "00000000-0000-7000-8000-0000000000d1"
_HOME = "00000000-0000-7000-8000-0000000000d2"
_COMPANY = "00000000-0000-7000-8000-0000000000d3"
_OFFICE = "00000000-0000-7000-8000-0000000000d4"
_SLACK_SECRET = "not-a-real-signing-secret"
_HOOK = "not-a-real-telegram-secret"


class _Entry:
    def __init__(self, name: str, value: str) -> None:
        self.name = name
        self.value = value


class _Drafts:
    """The real drafter, except a mention that says REFUSE becomes a bulk reply."""

    def __init__(self, inner) -> None:
        self.inner = inner

    async def draft_reply(self, ctx, request):
        outside = getattr(request, "outside", ()) or ()
        text = getattr(outside[0], "text", "") if outside else ""
        if "REFUSE" in str(text):
            return SimpleNamespace(text="bulk reply", language="en")
        return await self.inner.draft_reply(ctx, request)


def _listen() -> SimpleNamespace:
    named = os.environ.get("KAZMAX_TEST_DATABASE")
    if named:
        return SimpleNamespace(admin=named, container=None, owned=False)
    password = "kazmax-test-password"
    subprocess.run(["docker", "rm", "-f", _CONTAINER], capture_output=True, check=False)
    proc = subprocess.run(
        [
            "docker", "run", "-d", "--name", _CONTAINER, "--rm", "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or proc.stdout)[-500:])
    mapped = subprocess.run(
        ["docker", "port", _CONTAINER, "5432"], capture_output=True, text=True, check=False,
    )
    binding = mapped.stdout.strip().splitlines()[0]
    if not binding.startswith("127.0.0.1:"):
        raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
    port = binding.rsplit(":", 1)[1]
    admin = _conninfo("127.0.0.1", port, "postgres", "postgres", password)
    return SimpleNamespace(admin=admin, container=_CONTAINER, owned=True)


@pytest.fixture(scope="module")
def ready():
    """Start includes the Bluesky and Slack entry points. No live host."""
    from kazmax import start
    from kazmax.kernel import loader
    from kazmax.modules.storage.adapters.postgres import PostgresMigrator

    root = Path(__file__).resolve().parents[1]
    for folder in (root / "examples" / "bluesky", root / "examples" / "slack"):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    endpoints = (
        _Entry("bluesky.network", "kazmax_bluesky_network"),
        _Entry("slack.channel", "kazmax_slack_channel"),
    )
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
        exists = run(migrator.fetch_text("select 1 from pg_roles where rolname = 'kazmax_app'"))
        role = (
            f"alter role kazmax_app password '{app_password}' nosuperuser nobypassrls"
            if exists == "1"
            else f"create role kazmax_app login password '{app_password}' nosuperuser nobypassrls"
        )
        run(migrator.execute(role))
        run(migrator.execute("grant usage on schema public to kazmax_app"))
        run(migrator.execute(
            "grant select, insert, update, delete on all tables in schema public to kazmax_app"
        ))
        run(migrator.execute("grant execute on all functions in schema public to kazmax_app"))
        vault._values[_APP_REF] = _as_role(database, "kazmax_app", app_password)
        from kazmax.modules.storage.adapters.postgres import PostgresDatabase

        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        yield SimpleNamespace(migrator=migrator, started=started, app=app, vault=vault)
    finally:
        loader.find_modules = real
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def test_both_examples_run_through_the_runtime_beside_the_step_9_paths(ready) -> None:
    """Personal Bluesky and Company Slack, with X and Telegram in the same process."""
    run(_proof(ready))


def _ctx(tenant: str, workspace: str, trace: str) -> Context:
    return Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=trace, workspace_id=UUID(workspace),
    )


async def _proof(ready) -> None:
    await _organisations(ready)
    from kazmax_bluesky_network.simulator import BlueskySimulator
    from kazmax_slack_channel.simulator import SlackChannelSimulator

    bluesky = BlueskySimulator()
    slack = SlackChannelSimulator()
    telegram_urls: list[str] = []
    bsky_server = await bluesky.serve()
    slack_server = await slack.serve()
    telegram_server = await asyncio.start_server(_telegram(telegram_urls), "127.0.0.1", 0)
    model_seen: list[bytes] = []
    model_server = await asyncio.start_server(_model(model_seen), "127.0.0.1", 0)
    try:
        bsky_port = bsky_server.sockets[0].getsockname()[1]
        slack_port = slack_server.sockets[0].getsockname()[1]
        telegram_port = telegram_server.sockets[0].getsockname()[1]
        model_port = model_server.sockets[0].getsockname()[1]
        await _paths(
            ready, bluesky, slack, telegram_urls, bsky_port, slack_port,
            telegram_port, model_port, model_seen,
        )
    finally:
        for server in (bsky_server, slack_server, telegram_server, model_server):
            server.close()
            await server.wait_closed()
    assert example_names_in_the_core() == []
    assert example_option_collisions() == []


async def _paths(
    ready, bluesky, slack, telegram_urls, bsky_port, slack_port, telegram_port, model_port, model_seen,
) -> None:
    config = {"database": ready.app}
    store = PostgresConversationStore(config, registries=ready.started.registries)
    journal = PostgresEffectJournal(config)
    flows = PostgresFlowStore(config)
    rules = _Rules()
    http = PinnedHttpClient()
    registry = build_registry(ready.started.modules, ready.started.registries, {
        "database": ready.app, "http": http, "secrets": ready.vault, "allow_private": True,
    })
    from kazmax.modules.networks.x.adapters.simulator import FakeX

    api = FakeX()
    network = registry.network("x.network")
    network.config.update({"store": store, "api": api, "journal": journal, "flows": flows})
    registry.network("bluesky.network").config["base_url"] = f"http://127.0.0.1:{bsky_port}"
    registry.channel("slack.channel").config["base_url"] = f"http://127.0.0.1:{slack_port}"
    registry.channel("channel.telegram").config["base_url"] = f"http://127.0.0.1:{telegram_port}"
    personal = _ctx(_PERSONAL, _HOME, "personal")
    company = _ctx(_COMPANY, _OFFICE, "company")
    from kazmax.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
    from kazmax.modules.storage.ports import RouteKind

    routes = PostgresTenantRoutes({"database": ready.app})
    hook_key = "hook-" + personal.tenant_id.hex
    await routes.add(personal, RouteKind.CHANNEL_WEBHOOK, hook_key)
    resolved = await routes.resolve(RouteKind.CHANNEL_WEBHOOK, hook_key)
    assert resolved == personal.tenant_id
    assert await routes.resolve(RouteKind.CHANNEL_WEBHOOK, "no-such-key") is None
    with pytest.raises(PolicyRefused):
        await routes.add(company, RouteKind.CHANNEL_WEBHOOK, hook_key)
    personal = _ctx(str(resolved), _HOME, "personal")
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        rules, None, store, network, rules, ready.started.registries, ready.app, registry,
    )
    drafting = _Drafts(DraftingService(None, OllamaProvider({
        "base_url": f"http://127.0.0.1:{model_port}", "model": "local", "http": http,
    })))
    links = PostgresChannelLinks({"database": ready.app})
    effects = EffectService(journal, PostgresKillSwitch(config), None)  # type: ignore[arg-type]
    desk = ApprovalDesk(
        ready.app, None, governor._open_request, governor._mark_executed, links, registry,
        registries=ready.started.registries, effects=effects,
    )
    telegram_desk = ApprovalDesk(
        ready.app, None, governor._open_request, governor._mark_executed, links, registry,
        registries=ready.started.registries, effects=effects,
    )
    flow = FlowService(
        flows, store, ready.started.registries, governor,
        effects, network, drafting, desk,
        registry, modules=ready.started.modules,
    )
    host = Host(registry, store, flow)
    await _personal(ready, personal, api, network, flow, host, store, bluesky, model_seen)
    await _company(
        ready, company, api, network, flow, host, desk, telegram_desk, store, slack,
        telegram_urls,
    )


async def _worker_pass(ctx, host, flows) -> int:
    """The real worker pass: poll only stores, the worker hands the work on."""
    from kazmax.modules.runtime.services.worker import RuntimeWorker

    return await RuntimeWorker(host, flows, organisations=(ctx,)).pass_once()


async def _personal(ready, ctx, api, network, flow, host, store, bluesky, model_seen) -> None:
    await api.sim_seed_account(ctx, "madeup")
    started = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, started.state, "sim")
    await flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer on X", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
        network_id="x.network",
    ))
    saved = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("bluesky.network"), external_id="did:madeup", handle="madeup",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
        display_name="Made Up",
    ))
    await flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer on Bluesky", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
        network_id="bluesky.network",
    ))
    bluesky.inject_mention("m1", "did:madeup", "alice", "alice", "REFUSE this")
    await host.poll(ctx, saved)
    assert await _worker_pass(ctx, host, flow) == 0
    assert await _count(ready, ctx, "conv_publications") == 0
    bluesky.inject_mention("m2", "did:madeup", "beth", "beth", "please answer")
    await host.poll(ctx, saved)
    assert await _worker_pass(ctx, host, flow) == 1
    assert await _count(ready, ctx, "conv_publications") == 1
    assert any("A fixed local answer." in post for post in bluesky.posts)
    assert b"<<<OUTSIDE" in model_seen[0]
    status = await _value(
        ready, ctx,
        "select status from effect_journal where tenant_id = %s and kind = 'conversations.reply' "
        "order by created_at desc limit 1",
        (ctx.tenant_id,),
    )
    assert status == "done"
    note = await _value(ready, ctx, "select body from bluesky_notes")
    assert note == "A fixed local answer."
    external = await _value(ready, ctx, "select external_id from bluesky_notes")
    await _sql(
        ready, ctx,
        "insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject, "
        "kind, network_at) values (%s, %s, %s, %s, 'content', 'deleted', now())",
        (new_id(), ctx.tenant_id, saved, external),
    )
    assert await _value(ready, ctx, "select body from bluesky_notes") == ""

    mentions = XMentionService(api, None, None, None, None, None, None, store)
    other = await api.sim_inject_post(ctx, "sam", "a post by someone else")
    post = await api.sim_inject_mention(
        ctx, XAccountId(account.id), "carol", "please answer @madeup", in_reply_to=XPostRef(str(other.id)),
    )
    await mentions.poll(ctx, XAccountId(account.id))
    found = await _value(
        ready, ctx, "select id::text from conv_interactions where external_id = %s", (str(post.id),),
    )
    await flow.run(ctx, UUID(str(found)))
    assert await _count(ready, ctx, "conv_publications") == 2


async def _company(
    ready, ctx, api, network, flow, host, desk, telegram_desk, store, slack, telegram_urls,
) -> None:
    member = await _approver(ready, _COMPANY)
    slack_id, hook_ref = await _slack_connection(ready, _COMPANY)
    telegram_id = await _telegram_connection(ready, _COMPANY, hook_ref)
    desk.connection = ChannelConnection(
        id=slack_id, kind="slack.channel", name="slack", adapter="slack.channel",
        secret_refs={"webhook_secret": f"secret://{hook_ref}"},
    )
    ready.vault._values[f"secret://{hook_ref}"] = _SLACK_SECRET
    before = await _count(ready, ctx, "channel_links")
    stale = _slack_body("message", "U1", "D1", "nope", "s1")
    await desk.receive(ctx, _signed(_SLACK_SECRET, stale, str(int(time.time()) - 600)), stale)
    bad = {"X-Slack-Signature": "v0=bad", "X-Slack-Request-Timestamp": str(int(time.time()))}
    await desk.receive(ctx, bad, stale)
    assert await _count(ready, ctx, "channel_links") == before
    code = await desk.issue_code(ctx, member)
    good = _slack_body("message", "U1", "D1", code, "s2")
    headers = _signed(_SLACK_SECRET, good, str(int(time.time())))
    await desk.receive(ctx, headers, good)
    assert await _count(ready, ctx, "channel_links") == before + 1
    await desk.receive(ctx, headers, good)
    assert await _count(ready, ctx, "channel_links") == before + 1

    await api.sim_seed_account(ctx, "madeup")
    started = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, started.state, "sim")
    await flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Approve on Slack", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
        network_id="x.network",
    ))
    mentions = XMentionService(api, None, None, None, None, None, None, store)
    other = await api.sim_inject_post(ctx, "sam", "a company post")
    post = await api.sim_inject_mention(
        ctx, XAccountId(account.id), "dina", "please answer @madeup", in_reply_to=XPostRef(str(other.id)),
    )
    await mentions.poll(ctx, XAccountId(account.id))
    found = UUID(str(await _value(
        ready, ctx, "select id::text from conv_interactions where external_id = %s", (str(post.id),),
    )))
    await flow.run(ctx, found)
    assert await _count(ready, ctx, "conv_publications") == 0
    assert any("A fixed local answer." in card["text"] for card in slack.cards)
    card_status = await _value(
        ready, ctx,
        "select status from effect_journal where tenant_id = %s and kind = 'channel.card' limit 1",
        (ctx.tenant_id,),
    )
    assert card_status == "done"
    card = await _value(
        ready, ctx,
        "select id::text from channel_approval_cards where member_id = %s and status = 'pending'",
        (member,),
    )
    press = _slack_body("button", "U1", "D1", f"approve:{card}", "s3")
    signed = _signed(_SLACK_SECRET, press, str(int(time.time())))
    await desk.receive(ctx, signed, press)
    await _worker_pass(ctx, host, flow)
    assert await _count(ready, ctx, "conv_publications") == 1
    decisions = await _count(ready, ctx, "approval_decisions")
    governor = await _count(ready, ctx, "governor_decisions")
    await desk.receive(ctx, signed, press)
    await _worker_pass(ctx, host, flow)
    assert await _count(ready, ctx, "approval_decisions") == decisions
    assert await _count(ready, ctx, "governor_decisions") == governor
    assert await _count(ready, ctx, "conv_publications") == 1
    with pytest.raises(PolicyRefused):
        await flow._publish_approved(ctx, found)
    assert await _count(ready, ctx, "conv_publications") == 1
    decisions = await _count(ready, ctx, "approval_decisions")
    governor = await _count(ready, ctx, "governor_decisions")
    effects = await _count(ready, ctx, "effect_journal")
    cards = len(slack.cards)
    await desk.receive(ctx, signed, press)
    await _worker_pass(ctx, host, flow)
    assert await _count(ready, ctx, "approval_decisions") == decisions
    assert await _count(ready, ctx, "governor_decisions") == governor
    assert await _count(ready, ctx, "conv_publications") == 1
    assert await _count(ready, ctx, "effect_journal") == effects
    assert len(slack.cards) == cards
    with pytest.raises(PolicyRefused):
        await flow._publish_approved(ctx, found)
    assert await _count(ready, ctx, "conv_publications") == 1

    bot = new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{bot}', '{_COMPANY}', 'telegram-bot', 'channel')"
    )
    telegram_desk.connection = ChannelConnection(
        id=telegram_id, kind="channel.telegram", name="telegram", adapter="channel.telegram",
        secret_refs={
            "webhook_secret": f"secret://{hook_ref}",
            "bot_token": f"secret://{bot}",
        },
    )
    flow._approvals = telegram_desk
    ready.vault._values[f"secret://{hook_ref}"] = _HOOK
    ready.vault._values[f"secret://{bot}"] = "made-up-token"
    telegram_code = await telegram_desk.issue_code(ctx, member)
    await telegram_desk.receive(
        ctx, {"X-Telegram-Bot-Api-Secret-Token": _HOOK}, _telegram_message("201", telegram_code),
    )
    second = await api.sim_inject_mention(
        ctx, XAccountId(account.id), "erin", "another @madeup", in_reply_to=XPostRef(str(other.id)),
    )
    await mentions.poll(ctx, XAccountId(account.id))
    second_id = UUID(str(await _value(
        ready, ctx, "select id::text from conv_interactions where external_id = %s", (str(second.id),),
    )))
    await flow.run(ctx, second_id)
    assert telegram_urls
    assert await _count(ready, ctx, "conv_publications") == 1


async def _organisations(ready) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_PERSONAL}', 'person', 'Person', 'شخص', 'individual'), "
        f"('{_COMPANY}', 'company', 'Company', 'شركة', 'company')"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_HOME}', '{_PERSONAL}', 'home', 'Home', 'البيت'), "
        f"('{_OFFICE}', '{_COMPANY}', 'office', 'Office', 'المكتب')"
    )
    profiles = load_registered(ready.started.modules)
    for tenant, profile_id in ((_PERSONAL, "profiles.personal"), (_COMPANY, "profiles.company")):
        sqls: list[str] = []
        apply_profile(
            profiles[profile_id], profiles, ready.started.modules, ready.started.registries,
            tenant, sqls.append,
        )
        await ready.migrator.execute(sqls[0])
    found, resolved = examine(
        profiles["profiles.personal"], profiles,
        ready.started.modules, ready.started.registries,
    )
    assert found == () and resolved is not None
    stored = await ready.migrator.fetch_text(
        f"select kazmax_tenant_settings_json('{_PERSONAL}'::uuid)::text"
    )

    def query(sql: str) -> str:
        if "kazmax_tenant_option_choices_json" in sql:
            return "[]"
        if "kazmax_tenant_settings_json" not in sql:
            raise AssertionError(sql)
        return stored

    added: list[str] = []
    add_module(
        "bluesky.network", profiles, ready.started.modules, ready.started.registries,
        _PERSONAL, added.append, query=query,
    )
    await ready.migrator.execute(added[0])
    company_stored = await ready.migrator.fetch_text(
        f"select kazmax_tenant_settings_json('{_COMPANY}'::uuid)::text"
    )

    def company_query(sql: str) -> str:
        if "kazmax_tenant_option_choices_json" in sql:
            return "[]"
        if "kazmax_tenant_settings_json" not in sql:
            raise AssertionError(sql)
        return company_stored

    slack: list[str] = []
    add_module(
        "slack.channel", profiles, ready.started.modules, ready.started.registries,
        _COMPANY, slack.append, query=company_query,
    )
    await ready.migrator.execute(slack[0])


async def _approver(ready, tenant: str):
    user, member, role = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'ada-{tenant[:8]}@madeup.test', 'ada-{tenant[:8]}@madeup.test', 'ada')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'ada')"
    )
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'reviewer', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{tenant}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{tenant}', '{member}', '{role}', 'tenant')"
    )
    return member


async def _slack_connection(ready, tenant: str):
    hook, connection = new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{tenant}', 'slack-hook', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{connection}', '{tenant}', 'slack.channel', 'slack', '{hook}', 'active')"
    )
    return connection, hook


async def _telegram_connection(ready, tenant: str, hook: str):
    connection = new_id()
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{connection}', '{tenant}', 'channel.telegram', 'telegram', '{hook}', 'active')"
    )
    return connection


def _signed(secret: str, body: bytes, timestamp: str) -> dict[str, str]:
    from kazmax_slack_channel.checks import slack_signature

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


def _telegram_message(user: str, text: str) -> bytes:
    return json.dumps({
        "message": {"message_id": 1, "text": text, "chat": {"id": user}, "from": {"id": user}},
    }).encode()


def _model(seen: list[bytes]):
    async def handle(reader, writer) -> None:
        seen.append(await reader.read(65536))
        body = b'{"message":{"role":"assistant","content":"A fixed local answer."},"done":true}'
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body))
        writer.write(body)
        await writer.drain()
        writer.close()

    return handle


def _telegram(urls: list[str]):
    async def handle(reader, writer) -> None:
        data = await reader.read(65536)
        line = data.split(b"\r\n", 1)[0].decode()
        parts = line.split(" ")
        urls.append(parts[1] if len(parts) > 1 else "")
        body = b'{"ok":true,"result":{"message_id":1}}'
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body))
        writer.write(body)
        await writer.drain()
        writer.close()

    return handle


async def _count(ready, ctx, table: str) -> int:
    return int(await _value(ready, ctx, f"select count(*) from {table}"))


async def _value(ready, ctx, sql, params=()):
    return await ready.app.transaction(ctx, lambda session: session.fetch_value(sql, params))


async def _sql(ready, ctx, sql, params) -> None:
    await ready.app.transaction(ctx, lambda session: session.execute(sql, params))
