"""One signed webhook, one approval in a chat app, one reply, through build_runtime.

Needs Docker and pgvector/pgvector:pg18. Skips unless KAZMAX_LINE_E2E=1. It starts its own
container, publishes it on 127.0.0.1 only, and removes it. Nothing leaves this machine.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

import pytest

from kazmax.composition import RuntimeNeeds, build_runtime
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.errors import NotWired
from kazmax.kernel.ids import TenantId, WorkspaceId
from kazmax.kernel.loader import find_modules
from kazmax.kernel.registry import registries_at_start
from kazmax.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, Draft, DraftId, DraftState, DraftVersion,
    NetworkId, ReplyWindow,
)
from kazmax.modules.flows.ports import Flow, FlowApproval, FlowStatus
from kazmax.modules.profiles.services.profiles import apply_profile, install_rules, load_registered
from kazmax.modules.runtime.services.registry import build_registry
from kazmax.modules.security.ports import OutboundResponse, SecretValue
from kazmax.modules.storage.adapters.postgres import PostgresDatabase
from kazmax.testing.check import ordered_migrations
from kazmax_line_network import simulator as line

pytestmark = pytest.mark.skipif(os.environ.get("KAZMAX_LINE_E2E") != "1", reason="set KAZMAX_LINE_E2E=1")

_NAME = f"kazmax-line-e2e-{uuid.uuid4().hex[:8]}"
_REVIEWER = 4242


def _docker(*args: str, stdin: str | None = None) -> str:
    done = subprocess.run(["docker", *args], input=None if stdin is None else stdin.encode("utf-8"),
                          capture_output=True, check=False)
    if done.returncode:
        raise RuntimeError(done.stderr.decode("utf-8", "replace")[-800:])
    return done.stdout.decode("utf-8", "replace")


def _psql(sql: str) -> str:
    return _docker("exec", "-i", _NAME, "psql", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1",
                   "-U", "postgres", "-d", "postgres", "-q", "-t", "-A", stdin=sql).strip()


@pytest.fixture(scope="module")
def dsn():
    _docker("run", "-d", "--rm", "--name", _NAME, "-p", "127.0.0.1::5432",
            "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "pgvector/pgvector:pg18")
    try:
        for _ in range(240):
            try:
                _psql("select 1")
                break
            except RuntimeError:
                time.sleep(0.5)
        modules = find_modules()
        for _label, path in ordered_migrations(modules):
            _psql(path.read_text(encoding="utf-8"))
        _psql(install_rules(registries_at_start(modules), modules))
        _psql("create role app login nosuperuser nobypassrls;"
              "grant usage on schema public to app;"
              "grant select, insert, update, delete on all tables in schema public to app;"
              "grant usage, select on all sequences in schema public to app;"
              "grant execute on all functions in schema public to app;")
        port = _docker("port", _NAME, "5432").split()[0].rsplit(":", 1)[1]
        yield f"postgresql://app@127.0.0.1:{port}/postgres"
    finally:
        _docker("rm", "-f", _NAME)


class Vault:
    """A made-up vault. It resolves by reference id."""

    def __init__(self, dsn: str, values: dict[str, str]) -> None:
        self.dsn, self.values = dsn, values

    def reveal_connection(self, ref: str) -> str:
        return self.dsn

    async def reveal(self, ref: str) -> str:
        """The built-in chat adapter calls this, with the reference as text."""
        return next(v for k, v in self.values.items() if k in ref)

    async def resolve(self, ctx, ref):
        uri = ref.uri()
        return SecretValue(next(v for k, v in self.values.items() if k in uri))


class Http:
    """LINE requests go to the simulator. Chat app requests are recorded."""

    def __init__(self, sim: line.LineSimulator) -> None:
        self.sim, self.chat = sim, []

    async def request(self, ctx, request):
        if "/v2/bot/message/" in request.url:
            return await self.sim.request(ctx, request)
        self.chat.append(request)
        body = json.dumps({"ok": True, "result": {"message_id": len(self.chat)}}).encode()
        return OutboundResponse(status=200, headers={}, body=body)


def _chat(update: int, **payload) -> tuple[dict[str, str], bytes]:
    return ({"x-telegram-bot-api-secret-token": "made-up-hook"},
            json.dumps({"update_id": update, **payload}).encode())


def test_webhook_to_approved_reply_to_push_to_unsend(dsn) -> None:
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(_run(dsn), loop_factory=factory)


async def _run(dsn: str) -> None:
    tenant, workspace, user, member, role, connection = (uuid.uuid4() for _ in range(6))
    token_ref, bot_ref, hook_ref = (uuid.uuid4() for _ in range(3))
    _psql(f"""
      insert into tenants (id, slug, name_en, name_ar)
        values ('{tenant}', 'made-up', 'Made up', 'تجربة');
      insert into workspaces (id, tenant_id, slug, name_en, name_ar)
        values ('{workspace}', '{tenant}', 'main', 'Main', 'رئيسي');
      insert into users (id, email, email_folded) values ('{user}', 'r@example.test', 'r@example.test');
      insert into members (id, tenant_id, user_id, status)
        values ('{member}', '{tenant}', '{user}', 'active');
      insert into roles (id, tenant_id, key, name_en, name_ar)
        values ('{role}', '{tenant}', 'reviewer', 'Reviewer', 'مراجع');
      insert into role_permissions (id, tenant_id, role_id, permission)
        values ('{uuid.uuid4()}', '{tenant}', '{role}', 'approval.decide');
      insert into member_roles (id, tenant_id, member_id, role_id)
        values ('{uuid.uuid4()}', '{tenant}', '{member}', '{role}');
    """)
    sim = line.LineSimulator()
    http = Http(sim)
    vault = Vault(dsn, {str(token_ref): "made-up-access-token", str(bot_ref): "made-up-bot",
                        str(hook_ref): "made-up-hook"})
    database = PostgresDatabase({"dsn_ref": f"secret://{uuid.uuid4()}", "secrets": vault})
    modules = find_modules()
    registries = registries_at_start(modules)
    ctx = Context(tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid.uuid4()),
                  trace_id="line-e2e", workspace_id=WorkspaceId(workspace))

    async def write(sql: str) -> None:
        async def work(session):
            await session.execute(sql)

        await database.transaction(ctx, work)

    statements: list[str] = []
    profiles = load_registered(modules)
    chosen = profiles["line.profile"]
    # "closed" (the shipped profile) refuses every private send to a person not listed.
    chosen = dataclasses.replace(chosen, settings=tuple(
        (key, "open" if key == "governor.circuit.default" else value)
        for key, value in chosen.settings))
    # The chat app's option is not the network profile's; add it to this organisation's copy.
    chosen = dataclasses.replace(chosen, options_on=(*chosen.options_on, "channel.telegram"))
    apply_profile(chosen, {**profiles, chosen.id: chosen}, modules, registries, str(tenant),
                  statements.append)
    for statement in statements:
        await write(statement)
    for ref, label in ((bot_ref, "bot"), (hook_ref, "hook")):
        _psql(f"insert into secret_refs (id, tenant_id, name, purpose) "
              f"values ('{ref}', '{tenant}', '{label}', 'made up')")
    _psql(f"""insert into channel_connections (id, tenant_id, kind, name, bot_token_ref_id,
      signing_secret_ref_id, status) values ('{connection}', '{tenant}', 'channel.telegram', 'made up',
      '{bot_ref}', '{hook_ref}', 'active')""")

    config = {"database": database, "http": http, "secrets": vault, "secret": sim.secret,
              "allow_private": True,
              "base_url": "http://127.0.0.1:9"}
    registry = build_registry(modules, registries, config)
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=registries, modules=modules, secrets=vault,
        models=object(), http=http, registry=registry,
    ))
    account = ConnectedAccount(
        id=ConnectedAccountId(uuid.uuid4()), workspace_id=WorkspaceId(workspace),
        network=NetworkId("line.network"), external_id=line.DESTINATION, handle="made-up",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
        reply_window=ReplyWindow.NONE,
    )
    await runtime.store.save_account(ctx, account)
    _psql(f"insert into line_accounts (id, tenant_id, account_id, access_token_ref) values "
          f"('{uuid.uuid4()}', '{tenant}', '{account.id}', '{token_ref}')")

    # Link the reviewer in the chat app.
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member)
    who = {"id": _REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": _REVIEWER, "type": "private"}
    await desk.receive(ctx, *_chat(1, message={"message_id": 1, "date": int(time.time()), "chat": room,
                                              "from": who, "text": f"/link {code}"}))
    print("linked:", _psql("select count(*) from channel_links where verified_at is not null"))
    adapter = registry.network("line.network")

    policy = uuid.uuid4()
    _psql(f"insert into approval_policies (id, tenant_id, action, required_approvals) "
          f"values ('{policy}', '{tenant}', 'conversations.send_private', 1)")

    async def round_trip(number: int, text: str, answer: str) -> None:
        headers, body = sim.webhook(line.message(text, int(time.time() * 1000), number))
        assert await adapter.verify_webhook(headers, body) is True
        assert await adapter.verify_webhook(headers, body + b" ") is False
        await runtime.host.webhook(ctx, account.id, headers, body)
        row = json.loads(_psql(
            "select json_build_object('id', id, 'thread', conversation_id, "
            "'person', person_id, 'text', text) "
            f"from conv_interactions where external_id = 'made-up-message-{number}'"))
        print("stored:", row)
        await runtime.worker.pass_once()  # intake is handled while no flow exists
        flow_id = uuid.uuid4()
        await runtime.flows.create_flow(ctx, Flow(
            id=flow_id, name=f"made up {number}", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id="flows.send_private", approval=FlowApproval.POLICY,
            network_id="line.network", interaction_kind="line.message",
            approval_policy_id=policy))
        draft = Draft(id=DraftId(uuid.uuid4()), account_id=account.id, action="conversations.send_private",
                      state=DraftState.DRAFTING, created_at=datetime.now(timezone.utc),
                      in_reply_to=uuid.UUID(row["id"]), conversation_id=uuid.UUID(row["thread"]))
        version = DraftVersion(id=uuid.uuid4(), draft_id=draft.id, number=1, text=answer,
                               language="en", written_at=datetime.now(timezone.utc), by_agent=True)
        draft_id = await runtime.store.create_draft(ctx, draft, version)
        before, cards = len(sim.requests), len(http.chat)
        try:
            print("send_private:", await runtime.flow.send_private(
                ctx, account.id, uuid.UUID(row["person"]), draft_id))
        except Exception:
            print("decisions:", _psql("select row_to_json(d) from governor_decisions d"))
            raise
        await runtime.worker.pass_once()
        assert len(sim.requests) == before, "something was sent before a person approved"
        sent = [json.loads(item.body) for item in http.chat[cards:] if item.body]
        buttons = [b["callback_data"] for item in sent if "reply_markup" in item
                   for row_ in item["reply_markup"]["inline_keyboard"] for b in row_]
        assert buttons, f"no approval card: {sent}"
        press = next(item for item in buttons if item.startswith("approve:"))
        await desk.receive(ctx, *_chat(10 + number, callback_query={
            "id": f"press-{number}", "from": who, "data": press,
            "message": {"message_id": 5, "chat": room, "date": int(time.time())}}))
        await runtime.worker.pass_once()
        await runtime.worker.pass_once()
        assert len(sim.requests) == before + 1, _psql(
            "select to_jsonb(e) from effect_journal e; select to_jsonb(r) from flow_runs r; "
            "select status from channel_approval_cards; select to_jsonb(w) from approval_requests w; "
            "select to_jsonb(d) from governor_decisions d")
        print("sent:", sim.requests[-1].url, sim.requests[-1].body)

    await round_trip(1, "made up question", "made up answer")
    assert sim.requests[-1].url.endswith("/v2/bot/message/reply")

    adapter.config["now"] = time.time() + 3600  # the reply token is long dead at send time
    await round_trip(2, "another made up question", "another made up answer")
    assert sim.requests[-1].url.endswith("/v2/bot/message/push")

    # Unsend. KNOWN GAP (STUCK.md): nothing in KazmaX can record the deletion, so the text stays.
    headers, body = sim.webhook(line.message("made up, then unsent", int(time.time() * 1000), 7))
    await runtime.host.webhook(ctx, account.id, headers, body)
    headers, body = sim.webhook(line.unsend("made-up-message-7", int(time.time() * 1000), 3))
    assert await adapter.verify_webhook(headers, body) is True
    await runtime.host.webhook(ctx, account.id, headers, body)
    (_destination, deletion), = adapter.unsent(body)
    with pytest.raises(NotWired):
        await runtime.store.mark_content_deleted(
            ctx, account.id, deletion.external_id, deletion.deleted_at)
    print("unsent row:", _psql("select text, deleted_on_network_at is not null from conv_interactions "
                               "where external_id = 'made-up-message-7'"))
    print("tombstones:", _psql("select count(*) from conv_network_deletions"))

    # Follow and block.
    for event in (line.follow(int(time.time() * 1000), 4), line.unfollow(int(time.time() * 1000), 5)):
        headers, body = sim.webhook(event)
        await runtime.host.webhook(ctx, account.id, headers, body)
    await runtime.worker.pass_once()
    print("kinds:", _psql("select kind, visibility from conv_interactions order by received_at"))
    print("work:", _psql("select status, count(*) from conv_intake_work group by status"))
    print("requests to LINE:", len(sim.requests))
    assert (line.DESTINATION, line.USER) in adapter._blocked
