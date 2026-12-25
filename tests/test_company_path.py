"""The Company path: a public reply waits for a Telegram approval. No live host.

Postgres, the model and Telegram are on 127.0.0.1. The bot token is a vault
reference. The request path is the Bot API's ``/bot<token>/METHOD``. The
simulated server's log and every error mask it.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
from kazsocial.modules.conversations.ports import DraftVersion
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.adapters.postgres import PostgresDecisionLog
from kazsocial.modules.governor.ports import Decision, DecisionId, Outcome as DecisionOutcome
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.networks.x.adapters.simulator import FakeX
from kazsocial.modules.networks.x.ports import XAccountId
from kazsocial.modules.networks.x.services.mentions import XMentionService
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.ports import redact_secrets
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from conftest import CheckedDrafts
from test_personal_path import _Rules, answer_model
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_CONTAINER = f"kazsocial-pg18-company-{uuid4().hex[:10]}"
_REF = "secret://00000000-0000-7000-8000-0000000000e3"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000e4"
_TENANT = "00000000-0000-7000-8000-0000000000b1"
_WORKSPACE = "00000000-0000-7000-8000-0000000000b2"
_TOKEN = "bot-token-not-in-urls"
_HOOK = "hook-secret-not-a-token"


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


@pytest.fixture(scope="module")
def ready():
    from kazsocial import start
    from kazsocial.modules.storage.adapters.postgres import PostgresMigrator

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
        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        yield SimpleNamespace(migrator=migrator, started=started, app=app)
    finally:
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def test_the_company_path_approves_in_telegram(ready: SimpleNamespace) -> None:
    """A card on the simulated Telegram API approves one reply, and the negatives do not."""
    run(_path(ready))


def test_a_link_code_burns_on_reuse_expiry_and_the_attempt_limit(ready: SimpleNamespace) -> None:
    """Five tries are allowed. A group, another connection, expiry or reuse burns the code."""
    run(_link_codes(ready))


def test_two_connections_keep_their_own_adapter_and_their_own_code(ready: SimpleNamespace) -> None:
    """Two desks, one per chat app. A code from one cannot be redeemed on the other.

    Stale connection state in the store config is ignored. Each card leaves
    through the adapter the connection names, and a desk serves one connection.
    """
    run(_two_channels(ready))


async def _path(ready: SimpleNamespace) -> None:
    migrator = ready.migrator
    await migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'madeupco', 'Made Up Co', 'شركة وهمية', 'company') "
        "on conflict (id) do nothing"
    )
    await migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'desk', 'Desk', 'المكتب') on conflict (id) do nothing"
    )
    sqls: list[str] = []
    profiles = load_registered(ready.started.modules)
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules, ready.started.registries,
        _TENANT, sqls.append,
    )
    await migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="company", workspace_id=UUID(_WORKSPACE),
        permissions=frozenset({"behaviour.manage"}),
    )
    setting = await _value(
        ready, ctx, "select kazsocial_tenant_setting_text(%s, 'governor.public_approval')", (ctx.tenant_id,),
    )
    assert setting == "required"
    members = await _staff(ready)
    bot_ref, hook_ref, connection_id = await _connection(ready)
    urls: list[str] = []
    saw_token: list[bool] = []

    async def channel(reader, writer):
        await _telegram(reader, writer, urls, saw_token)

    model, model_port = await _serve(_model)
    channel_server, channel_port = await _serve(channel)
    try:
        await _walk(ready, ctx, model_port, channel_port, bot_ref, hook_ref, connection_id, members, urls)
    finally:
        model.close()
        channel_server.close()
        await model.wait_closed()
        await channel_server.wait_closed()
    assert urls and saw_token and all(saw_token)
    assert all(
        url.endswith((
            "/bot***/sendMessage", "/bot***/answerCallbackQuery", "/bot***/editMessageText",
        )) and _TOKEN not in url
        for url in urls
    )


async def _walk(ready, ctx, model_port, channel_port, bot_ref, hook_ref, connection_id, members, urls):
    config = {"database": ready.app}
    api = FakeX()
    rules = _Rules()
    http = PinnedHttpClient()
    secrets = MemoryVault({
        f"secret://{bot_ref}": _TOKEN,
        f"secret://{hook_ref}": _HOOK,
    })
    from kazsocial.composition import RuntimeNeeds, build_runtime

    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries, modules=ready.started.modules,
        secrets=secrets, models=OllamaProvider({
            "base_url": f"http://127.0.0.1:{model_port}", "model": "local", "http": http,
        }), policies=rules, moderation=rules, http=http, allow_private=True,
        connections=(ChannelConnection(
            id=connection_id, kind="channel.telegram", name="desk", adapter="channel.telegram",
            secret_refs={
                "bot_token": f"secret://{bot_ref}", "webhook_secret": f"secret://{hook_ref}",
            },
        ),),
    ))
    runtime.flow._drafting = CheckedDrafts(runtime.flow._drafting)
    store, flow, worker, governor = runtime.store, runtime.flow, runtime.worker, runtime.governor
    desk = runtime.desk
    telegram = runtime.registry.channel("channel.telegram")
    telegram.config.update({
        "base_url": f"http://127.0.0.1:{channel_port}", "secrets": secrets,
        "http": http, "allow_private": True,
    })
    network = runtime.registry.network("x.network")
    network.config.update({
        "store": store, "api": api, "journal": runtime.journal, "flows": runtime.flows,
    })
    decisions = PostgresDecisionLog(config)
    mentions = XMentionService(api, None, None, None, None, None, None, store)  # type: ignore[arg-type]
    await api.sim_seed_account(ctx, "madeup")
    started = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, started.state, "sim")
    account_id = XAccountId(account.id)
    await flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
        network_id="x.network",
    ))
    policy = new_id()
    await _sql(
        ready, ctx,
        "insert into approval_policies (id, tenant_id, action, required_approvals, priority) "
        "values (%s, %s, 'conversations.reply', 1, 0)",
        (policy, ctx.tenant_id),
    )
    before = await _links(ready, ctx)
    await desk.receive(ctx, _hook("nope"), _message("999", "999", "hello"))
    assert await _links(ready, ctx) == before
    for member, chat in members:
        code = await desk.issue_code(ctx, member)
        await desk.receive(ctx, _hook(_HOOK), _message(chat, chat, code))
    assert await _links(ready, ctx) == before + 3

    posted = await _mention(ready, api, mentions, ctx, account_id, "nina", "please @madeup")
    await flow.run(ctx, posted)
    assert await _published(ready, ctx) == 0
    request = UUID(str(await _value(
        ready, ctx, "select id::text from approval_requests order by created_at desc limit 1",
    )))
    assert await _permits(ready, ctx, request) is False
    early = Decision(
        id=DecisionId(new_id()), action="conversations.reply", account_id=account.id,
        outcome=DecisionOutcome.ALLOW, decided_at=datetime.now(timezone.utc),
        approval_request_id=request,
    )
    await decisions.record(ctx, early)
    with pytest.raises(PolicyRefused):
        await governor.permit(ctx, early.id)
    ada, ben, cy = members
    await desk.receive(ctx, _hook("forged"), _press(ada[1], await _card(ready, ctx, ada[0])))
    assert await _card_status(ready, ctx, ada[0]) == "pending"
    assert int(await _value(
        ready, ctx, "select count(*) from channel_approval_cards where member_id = %s", (cy[0],),
    )) == 0
    assert int(await _value(
        ready, ctx, "select count(*) from channel_messages where member_id = %s", (cy[0],),
    )) == 0
    assert await _permits(ready, ctx, request) is False
    await desk.receive(ctx, _hook(_HOOK), _press(ada[1], await _card(ready, ctx, ada[0])))
    await worker.pass_once()
    assert await _published(ready, ctx) == 1
    assert await _permits(ready, ctx, request) is False
    with pytest.raises(PolicyRefused):
        await flow._publish_approved(ctx, posted)
    assert await _published(ready, ctx) == 1

    edited = await _mention(ready, api, mentions, ctx, account_id, "omar", "edit @madeup")
    await flow.run(ctx, edited)
    draft_id = UUID(str(await _value(
        ready, ctx,
        "select draft_id::text from approval_requests where subject_id = %s and status = 'pending'",
        (edited,),
    )))
    await store.add_version(ctx, DraftVersion(
        id=new_id(), draft_id=draft_id, number=2, text="A revised local answer.",
        language="en", written_at=datetime.now(timezone.utc), by_agent=True,
    ))
    assert await _value(
        ready, ctx, "select status from approval_requests where subject_id = %s order by created_at limit 1",
        (edited,),
    ) == "superseded"
    assert await _value(
        ready, ctx,
        "select status from channel_approval_cards where approval_request_id = "
        "(select id from approval_requests where subject_id = %s order by created_at limit 1) limit 1",
        (edited,),
    ) == "void"
    interaction = await store.get_interaction(ctx, edited)
    draft = await store.get_draft(ctx, draft_id)
    version = (await store.versions(ctx, draft_id))[-1]
    await desk.open_card(ctx, interaction, draft, version, None)
    fresh = UUID(str(await _value(
        ready, ctx,
        "select id::text from approval_requests where subject_id = %s and status = 'pending'",
        (edited,),
    )))
    await desk.receive(ctx, _hook(_HOOK), _press(ada[1], await _card_for(ready, ctx, ada[0], fresh)))
    await worker.pass_once()
    assert await _published(ready, ctx) == 2
    with pytest.raises(PolicyRefused):
        await flow._publish_approved(ctx, edited)

    await _sql(
        ready, ctx, "update approval_policies set required_approvals = 2 where id = %s", (policy,),
    )
    pair = await _mention(ready, api, mentions, ctx, account_id, "pia", "two @madeup")
    await flow.run(ctx, pair)
    both = UUID(str(await _value(
        ready, ctx,
        "select id::text from approval_requests where subject_id = %s and status = 'pending'",
        (pair,),
    )))
    await desk.receive(ctx, _hook(_HOOK), _press(ada[1], await _card_for(ready, ctx, ada[0], both)))
    await worker.pass_once()
    assert await _permits(ready, ctx, both) is False
    with pytest.raises(PolicyRefused):
        await flow._publish_approved(ctx, pair)
    assert await _published(ready, ctx) == 2
    await desk.receive(ctx, _hook(_HOOK), _press(ben[1], await _card_for(ready, ctx, ben[0], both)))
    await worker.pass_once()
    assert await _published(ready, ctx) == 3
    assert await _permits(ready, ctx, both) is False
    with pytest.raises(PolicyRefused):
        await flow._publish_approved(ctx, pair)

    stale = await _mention(ready, api, mentions, ctx, account_id, "quin", "old @madeup")
    await flow.run(ctx, stale)
    old = UUID(str(await _value(
        ready, ctx,
        "select id::text from approval_requests where subject_id = %s and status = 'pending'",
        (stale,),
    )))
    card = await _card_for(ready, ctx, ada[0], old)
    await _sql(
        ready, ctx, "update channel_approval_cards set expires_at = now() - interval '1 hour' where id = %s",
        (card,),
    )
    # The presser is told the card expired (round 6b, send-9): it was silent before.
    _ANSWERED.clear()
    await desk.receive(ctx, _hook(_HOOK), _press(ada[1], card))
    assert len(_ANSWERED) == 1 and b"expired" in _ANSWERED[0], _ANSWERED
    assert await _card_row(ready, ctx, card) == "expired"
    assert await _permits(ready, ctx, old) is False
    assert await _published(ready, ctx) == 3
    stored = await _value(
        ready, ctx,
        "select coalesce(string_agg(body, ' '), '') from channel_messages",
    )
    refs = await _value(
        ready, ctx,
        "select coalesce(string_agg(coalesce(external_ref, name), ' '), '') from secret_refs",
    )
    assert _TOKEN not in str(stored)
    assert _TOKEN not in str(refs)
    try:
        await telegram_send_refused(telegram, desk.connection)
    except PolicyRefused:
        raise
    except Exception as exc:
        assert _TOKEN not in str(exc)
    bare = new_id()
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, workspace_id, kind, name) values "
        f"('{bare}', '{_TENANT}', '{_WORKSPACE}', 'channel.telegram', 'bare')"
    )
    status = await ready.migrator.fetch_text(
        f"select status from channel_connections where id = '{bare}'"
    )
    assert status == "disabled"
    with pytest.raises(Exception) as caught:
        await ready.migrator.execute(
            f"update channel_connections set status = 'active' where id = '{bare}'"
        )
    assert "channel_connections_secret_to_activate" in str(caught.value)


def _hook(secret: str) -> dict[str, str]:
    return {"X-Telegram-Bot-Api-Secret-Token": secret}


def _message(user: str, chat: str, text: str) -> bytes:
    return json.dumps({
        "message": {"message_id": 1, "text": text, "chat": {"id": chat, "type": "private"},
                    "from": {"id": user}},
    }).encode()


def _press(user: str, card) -> bytes:
    return json.dumps({
        "callback_query": {
            "id": "cb", "data": f"approve:{card}", "from": {"id": user},
            "message": {"message_id": 2, "chat": {"id": user, "type": "private"}},
        },
    }).encode()


async def _model(reader, writer) -> None:
    await answer_model(reader, writer)


#: What the simulated Telegram was given as the answer to each press.
_ANSWERED: list[bytes] = []


async def _telegram(reader, writer, urls: list[str], saw_token: list[bool]) -> None:
    data = await reader.readuntil(b"\r\n\r\n")
    size = [
        int(item.split(b":", 1)[1]) for item in data.split(b"\r\n")
        if item.lower().startswith(b"content-length:")
    ]
    said = await reader.readexactly(size[0]) if size else b""
    line = data.split(b"\r\n", 1)[0].decode()
    parts = line.split(" ")
    path = parts[1] if len(parts) > 1 else ""
    saw_token.append(f"/bot{_TOKEN}/" in path)
    urls.append(redact_secrets(path))
    if path.endswith("/answerCallbackQuery"):
        _ANSWERED.append(said)
    body = b'{"ok":true,"result":{"message_id":%d}}' % (len(urls))
    head = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)
    writer.write(head + body)
    await writer.drain()
    writer.close()


async def _serve(handler):
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def _staff(ready) -> list[tuple[UUID, str]]:
    rows = []
    for name, chat in (("ada", "101"), ("ben", "102"), ("cy", "103")):
        user, member = new_id(), new_id()
        await ready.migrator.execute(
            "insert into users (id, email, email_folded, display_name) values "
            f"('{user}', '{name}@madeup.test', '{name}@madeup.test', '{name}')"
        )
        await ready.migrator.execute(
            "insert into members (id, tenant_id, user_id, status, display_name) values "
            f"('{member}', '{_TENANT}', '{user}', 'active', '{name}')"
        )
        rows.append((member, chat))
    role, intern = new_id(), new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_TENANT}', 'reviewer', 'Reviewer', 'مراجع'), "
        f"('{intern}', '{_TENANT}', 'intern', 'Intern', 'متدرب')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_TENANT}', '{role}', 'approval.decide')"
    )
    for member, _chat in rows[:2]:
        await ready.migrator.execute(
            "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
            f"('{new_id()}', '{_TENANT}', '{member}', '{role}', 'tenant')"
        )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_TENANT}', '{rows[2][0]}', '{intern}', 'tenant')"
    )
    return rows


async def _connection(ready):
    bot, hook, connection = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{bot}', '{_TENANT}', 'telegram-bot', 'channel'), "
        f"('{hook}', '{_TENANT}', 'telegram-hook', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, workspace_id, kind, name, "
        "bot_token_ref_id, signing_secret_ref_id, status) values "
        f"('{connection}', '{_TENANT}', '{_WORKSPACE}', 'channel.telegram', 'desk', "
        f"'{bot}', '{hook}', 'active')"
    )
    return bot, hook, connection


async def _link_codes(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChatType

    tenant = "00000000-0000-7000-8000-0000000000c1"
    user, member = new_id(), new_id()
    first, second = new_id(), new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'codes', 'Codes', 'رموز', 'company') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'codes@madeup.test', 'codes@madeup.test', 'codes') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'codes') on conflict (id) do nothing"
    )
    for item, name in ((first, "codes-a"), (second, "codes-b")):
        await ready.migrator.execute(
            "insert into channel_connections (id, tenant_id, kind, name, status) values "
            f"('{item}', '{tenant}', 'staff.desk', '{name}', 'disabled') on conflict (id) do nothing"
        )
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="codes",
    )
    store = PostgresChannelLinks({"database": ready.app, "connection_id": second, "kind": "other.desk"})
    code = (await store.issue_code(ctx, member, "staff.desk", first)).code
    linked = await store.redeem_code(ctx, first, code, "sender", ChatType.DIRECT, "sender")
    assert linked is not None and linked.status.value == "active"
    assert linked.direct_chat_id == "sender"
    assert await store.redeem_code(ctx, first, code, "sender", ChatType.DIRECT, "sender") is None
    other = (await store.issue_code(ctx, member, "staff.desk", first)).code
    assert await store.redeem_code(ctx, second, other, "sender-2", ChatType.DIRECT, "sender-2") is None
    assert await store.redeem_code(ctx, first, other, "sender-2", ChatType.DIRECT, "sender-2") is None
    grouped = (await store.issue_code(ctx, member, "staff.desk", first)).code
    assert await store.redeem_code(ctx, first, grouped, "sender-3", ChatType.GROUP, "group-3") is None
    assert await store.redeem_code(ctx, first, grouped, "sender-3", ChatType.DIRECT, "sender-3") is None
    expiring = (await store.issue_code(ctx, member, "staff.desk", first)).code
    await ready.migrator.execute(
        "update channel_links set code_expires_at = now() - interval '1 minute' "
        "where verification_code_hash is not null"
    )
    assert await store.redeem_code(ctx, first, expiring, "sender-4", ChatType.DIRECT, "sender-4") is None
    for _ in range(5):
        assert await store.take_attempt(ctx, "staff.desk", "sender-5") is True
    assert await store.take_attempt(ctx, "staff.desk", "sender-5") is False
    blocked = (await store.issue_code(ctx, member, "staff.desk", first)).code
    assert await store.redeem_code(ctx, first, blocked, "sender-5", ChatType.DIRECT, "sender-5") is None


async def telegram_send_refused(channel, connection) -> None:
    from kazsocial.modules.channels.ports import OutgoingMessage
    from kazsocial.kernel.i18n import Locale

    broken = TelegramChannel({
        "base_url": "http://127.0.0.1:1", "secrets": channel.config["secrets"],
        "http": channel.config["http"], "allow_private": True, "timeout_s": 1,
    })
    try:
        await broken.send_message(
            None, connection, "1", OutgoingMessage(text="hi", locale=Locale.EN),  # type: ignore[arg-type]
        )
    except Exception as exc:
        assert _TOKEN not in str(exc)
        return
    raise AssertionError("a closed port answered")


async def _card(ready, ctx, member) -> str:
    found = await _value(
        ready, ctx,
        "select id::text from channel_approval_cards where member_id = %s and status = 'pending' "
        "order by created_at desc limit 1",
        (member,),
    )
    return str(found)


async def _card_for(ready, ctx, member, request) -> str:
    found = await _value(
        ready, ctx,
        "select id::text from channel_approval_cards where member_id = %s and approval_request_id = %s "
        "and status = 'pending' limit 1",
        (member, request),
    )
    return str(found)


async def _card_status(ready, ctx, member) -> str:
    return str(await _value(
        ready, ctx,
        "select status from channel_approval_cards where member_id = %s order by created_at desc limit 1",
        (member,),
    ))


async def _card_row(ready, ctx, card) -> str:
    return str(await _value(
        ready, ctx, "select status from channel_approval_cards where id = %s", (card,),
    ))


async def _links(ready, ctx) -> int:
    return int(await _value(
        ready, ctx, "select count(*) from channel_links where verified_at is not null",
    ))


async def _published(ready, ctx) -> int:
    return int(await _value(
        ready, ctx, "select count(*) from conv_publications where state = 'published'",
    ))


async def _permits(ready, ctx, request) -> bool:
    return await _value(ready, ctx, "select kazsocial_request_permits(%s, %s)",
        (ctx.tenant_id, request)) is True


async def _mention(ready, api, mentions, ctx, account_id, handle, text):
    from kazsocial.modules.networks.x.ports import XPostRef

    other = await api.sim_inject_post(ctx, "sam", "a post")
    post = await api.sim_inject_mention(
        ctx, account_id, handle, text, in_reply_to=XPostRef(str(other.id)),
    )
    await mentions.poll(ctx, account_id)
    found = await _value(
        ready, ctx, "select id::text from conv_interactions where external_id = %s", (str(post.id),),
    )
    return UUID(str(found))


async def _two_channels(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChatType, SentMessage
    from kazsocial.modules.conversations.ports import DraftId, InteractionId

    tenant = "00000000-0000-7000-8000-0000000000c3"
    user, member = new_id(), new_id()
    alpha_id, beta_id = new_id(), new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'twoch', 'Two', 'اثنان', 'company') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'two@madeup.test', 'two@madeup.test', 'two') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'two') on conflict (id) do nothing"
    )
    for item, name, kind in ((alpha_id, "alpha", "channel.alpha"), (beta_id, "beta", "channel.beta")):
        await ready.migrator.execute(
            "insert into channel_connections (id, tenant_id, kind, name, status) values "
            f"('{item}', '{tenant}', '{kind}', '{name}', 'disabled') on conflict (id) do nothing"
        )
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="two",
    )
    store = PostgresChannelLinks({
        "database": ready.app, "connection_id": beta_id, "kind": "channel.beta",
    })

    class _App:
        def __init__(self, name: str) -> None:
            self.name = name
            self.sent: list[str] = []
            self.config: dict[str, object] = {"secrets": None}

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx
            self.sent.append(f"{connection.adapter}:{chat_id}:{card.body}")
            return SentMessage(external_id=f"{self.name}-1", chat_id=chat_id)

        async def verify_webhook(self, headers, body, secret):
            del headers, body, secret
            return False

        async def parse_webhook(self, headers, body):
            del headers, body
            return ()

    class _Reg:
        def __init__(self, apps) -> None:
            self._apps = apps

        def channel(self, channel_id: str):
            return self._apps[channel_id]

    alpha, beta = _App("alpha"), _App("beta")

    def make_desk(connection) -> ApprovalDesk:
        desk = ApprovalDesk(
            _QuietDb(), None, _request, _done, links=store,
            adapters=_Reg({"channel.alpha": alpha, "channel.beta": beta}),
            registries=_ChannelRegs(),
            effects=EffectService(
                PostgresEffectJournal({"database": ready.app}),
                PostgresKillSwitch({"database": ready.app}),
                None,  # type: ignore[arg-type]
            ),
        )
        desk.connection = connection
        return desk

    alpha_desk = make_desk(ChannelConnection(
        id=alpha_id, kind="channel.alpha", name="alpha", adapter="channel.alpha",
    ))
    beta_desk = make_desk(ChannelConnection(
        id=beta_id, kind="channel.beta", name="beta", adapter="channel.beta",
    ))
    code = await alpha_desk.issue_code(ctx, member)
    assert await store.redeem_code(ctx, beta_id, code, "beta-user", ChatType.DIRECT, "chat-beta") is None
    assert await store.redeem_code(ctx, alpha_id, code, "alpha-user", ChatType.DIRECT, "chat-alpha") is None
    fresh = await alpha_desk.issue_code(ctx, member)
    linked = await store.redeem_code(ctx, alpha_id, fresh, "alpha-user", ChatType.DIRECT, "chat-alpha")
    assert linked is not None and str(linked.connection_id) == str(alpha_id)
    await store.set_direct_chat(ctx, linked.id, "chat-alpha")
    other = await beta_desk.issue_code(ctx, member)
    other_link = await store.redeem_code(ctx, beta_id, other, "beta-user", ChatType.DIRECT, "chat-beta")
    assert other_link is not None and str(other_link.connection_id) == str(beta_id)
    await store.set_direct_chat(ctx, other_link.id, "chat-beta")

    draft = SimpleNamespace(id=DraftId(new_id()))
    version = SimpleNamespace(
        number=1, text="approve this", needs_person=False, person_reason="")
    interaction = SimpleNamespace(account_id=new_id(), id=InteractionId(new_id()), person_id=None)
    await alpha_desk.open_card(ctx, interaction, draft, version, None)
    version = SimpleNamespace(
        number=1, text="the other card", needs_person=False, person_reason="")
    await beta_desk.open_card(ctx, interaction, draft, version, None)
    assert alpha.sent == ["channel.alpha:chat-alpha:approve this"]
    assert beta.sent == ["channel.beta:chat-beta:the other card"]


class _ChannelRegs:
    """The two made-up channels, so the desk can see that each option is on."""

    def __init__(self) -> None:
        from kazsocial.kernel.registry import RegistryKind

        self.entries = tuple(
            SimpleNamespace(
                kind=RegistryKind.OPTIONS, id=option_id, module="channels",
                value=SimpleNamespace(notes=""),
            )
            for option_id in ("channel.alpha", "channel.beta")
        )


class _QuietDb:
    async def transaction(self, ctx, work):
        del ctx

        class Session:
            async def execute(self, sql, args):
                del sql, args

            async def fetch_one(self, sql, args):
                del sql, args
                return {"id": new_id(), "expires_at": None}

            async def fetch_value(self, sql, args):
                del args
                if "kazsocial_account_workspace" in sql:
                    return new_id()  # the desk stops the card of an unstored account
                if "select workspace_id from channel_connections" in sql:
                    return None
                if "channel_connections" in sql:
                    return "active"
                return True

        return await work(Session())


async def _request(ctx, proposed, draft_id, number, policy_id=None):
    del ctx, proposed, draft_id, number, policy_id
    return new_id()


async def _done(ctx, request_id) -> None:
    del ctx, request_id


async def _value(ready, ctx, sql, params=()):
    return await ready.app.transaction(ctx, lambda session: session.fetch_value(sql, params))


async def _sql(ready, ctx, sql, params) -> None:
    await ready.app.transaction(ctx, lambda session: session.execute(sql, params))
