"""The whole runtime with the Telegram simulator, from a webhook to a sent reply.

Built from the guide's composition (``scripts/first_reply.py``). It needs an
empty, disposable Postgres with pgvector: put the owner's connection string,
in keyword form, in the file named by ``TELEGRAM_E2E_DSN_FILE``. The database
name must contain ``test``. The staff channel and the model are stand-ins on
127.0.0.1. Nothing leaves the machine and all content is made up.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
import tempfile
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

import pytest

from kazmax import start
from kazmax.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.i18n import Locale
from kazmax.kernel.ids import new_id
from kazmax.kernel.registry import registries_at_start
from kazmax.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazmax.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, ReplyWindow,
)
from kazmax.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazmax.modules.identity.adapters.users_postgres import PostgresUserStore
from kazmax.modules.models.adapters.ollama import OllamaProvider
from kazmax.modules.profiles.services.profiles import add_module, apply_profile, load_registered
from kazmax.modules.security.adapters.http import PinnedHttpClient
from kazmax.modules.security.adapters.vault import BuiltinVault
from kazmax.modules.security.ports import SecretValue
from kazmax.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazmax.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazmax.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore, PostgresOrgStore, PostgresTenantStore,
)
from kazmax.modules.tenancy.ports import (
    GrantId, Principal, PrincipalKind, RoleGrant, Scope, ScopeKind, TenantKind, TenantRequest,
)
from kazmax_telegram_network.adapters.network import new_webhook_secret
from kazmax_telegram_network.simulator import TelegramSimulator

HOOK_SECRET = "made-up-webhook-secret"
REVIEWER = 4242
HEADER = "x-telegram-bot-api-secret-token"


class Connections:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class Stand(BaseHTTPRequestHandler):
    """The staff chat app and the local model."""

    cards: list[dict] = []
    answers = 0

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            Stand.answers += 1
            answer = {"message": {"role": "assistant",
                                  "content": f"Made-up answer {Stand.answers}."}, "done": True}
        else:
            Stand.cards.append(body)
            answer = {"ok": True, "result": {"message_id": len(Stand.cards)}}
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args: object) -> None:
        del fmt, args


def buttons() -> list[str]:
    """Every approve button shown so far, oldest first, without repeats."""
    found = [
        button["callback_data"]
        for card in list(Stand.cards) if "reply_markup" in card
        for row in card["reply_markup"]["inline_keyboard"]
        for button in row if button.get("callback_data", "").startswith("approve:")
    ]
    return list(dict.fromkeys(found))


async def until(found, what: str, seconds: float = 45.0):
    for _ in range(int(seconds * 10)):
        value = found()
        if value:
            return value
        await asyncio.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


def say(step: str) -> None:
    print(step, flush=True)


async def main(owner: str, key_file: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)
    role = f"kazmax_example_{secrets.token_hex(8)}"
    password = secrets.token_hex(16)
    await prepare_runtime_role(migrator, role, password)
    connections.values["secret://app"] = f"{owner} user={role} password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})
    owner_db = PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections})
    slug = f"made-up-{secrets.token_hex(4)}"
    email, second = f"{slug}@example.test", f"{slug}-r@example.test"
    tenant = await PostgresTenantStore({"database": owner_db}).create_tenant(TenantRequest(
        name="Made Up Co", name_ar="شركة وهمية", slug=slug, kind=TenantKind.COMPANY,
        owner_email=email,
    ))

    # The organisation takes the Company profile, then adds this module.
    modules = started.modules
    profiles = load_registered(modules)
    written: list[str] = []
    apply_profile(profiles["profiles.company"], profiles, modules, started.registries,
                  str(tenant.id), written.append)
    await migrator.execute(written[0])

    import psycopg

    with psycopg.connect(owner) as connection:
        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module("telegram.network", profiles, modules, registries_at_start(modules),
                   str(tenant.id), query, query=query,
                   supplied={"telegram.contact.email": "ops@example.com"})
    say("module added")

    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="e2e")
    person = await users.find_by_email(email)
    first = await members.member_for_user(ctx, person.id)
    admin = Context(tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="e2e")
    workspace = await org.create_workspace(admin, "Main", name_ar="الرئيسي")
    ctx = ctx.in_workspace(workspace.id)
    person = await users.create_user(second, "Reviewer", Locale.EN)
    member = await members.add_member(admin, person.id, email=person.email, display_name="Reviewer")
    reviewer = await roles.role_by_key(ctx, "reviewer")
    await roles.grant(admin, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
        role_id=reviewer.id, scope=Scope(ScopeKind.TENANT),
    ))

    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    staff_token = await vault.put(ctx, "chat-bot-token", SecretValue("made-up"), purpose="channel")
    staff_hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")

    http = PinnedHttpClient()
    sim = TelegramSimulator()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={
            "channel.telegram": {"base_url": stand},
            "telegram.network": {"http": sim},
        },
    ))
    adapter = runtime.registry.network("telegram.network")

    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": staff_token.uri(), "webhook_secret": staff_hook.uri()},
    ))
    staff_key = connection.settings["webhook_key"]
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member.id)
    staff = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": REVIEWER, "type": "private"}
    update = [0]

    async def staff_sends(**payload) -> None:
        update[0] += 1
        await runtime.channels.receive_webhook(
            staff_key, {HEADER: HOOK_SECRET}, {},
            json.dumps({"update_id": update[0], **payload}).encode())

    await staff_sends(message={"message_id": 1, "date": 0, "chat": room, "from": staff,
                               "text": f"/link {code}"})

    # Two bots of one organisation, on one webhook address.
    bots: dict[str, tuple[ConnectedAccount, str, str]] = {}
    for bot_id in ("700001", "700002"):
        secret = new_webhook_secret(bot_id)
        hook = await vault.put(ctx, f"hook-{bot_id}", SecretValue(secret), purpose="network")
        token_value = f"{bot_id}:made-up-token"
        token = await vault.put(ctx, f"token-{bot_id}", SecretValue(token_value), purpose="network")
        account = ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=workspace.id,
            network=NetworkId("telegram.network"), external_id=bot_id, handle=f"bot{bot_id}",
            status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
            reply_window=ReplyWindow.NONE, webhook_secret_ref=hook.id,
        )
        await runtime.store.save_account(ctx, account)
        await adapter.save_token_ref(ctx, str(account.id), str(token.id))
        bots[bot_id] = (account, secret, token_value)
    key = await runtime.host.open_webhook(ctx, bots["700001"][0].id)
    await runtime.host.join_webhook(ctx, bots["700002"][0].id, key)

    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer private messages", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.send_private",
        approval=FlowApproval.AUTOMATIC, network_id="telegram.network",
        interaction_kind="telegram.message",
    ))
    await runtime.start()

    async def deliver(body: bytes, bot_id: str = "700001", expect: int = 200):
        reply = await runtime.host.receive_webhook(
            key, "POST", {}, {HEADER: bots[bot_id][1]}, body)
        assert reply.status == expect, (reply.status, reply.body)
        return reply

    seen: set[str] = set()

    async def card(what: str) -> str:
        found = await until(lambda: [b for b in buttons() if b not in seen], f"a card: {what}")
        seen.add(found[0])
        return found[0]

    async def press(data: str) -> None:
        await staff_sends(callback_query={
            "id": f"press-{update[0]}", "from": staff, "data": data,
            "message": {"message_id": 2, "chat": room, "date": 0}})

    now = int(datetime.now(timezone.utc).timestamp())

    # A forged header is refused.
    refused = await runtime.host.receive_webhook(
        key, "POST", {}, {HEADER: "700001_wrong"}, sim.message(1, 1, "hello", date=now))
    assert refused.status == 401

    # 1. A message comes in, a person approves, one reply goes out.
    await deliver(sim.message(555, 1, "Please help me.", date=now))
    button = await card("first message")
    assert sim.sent == [], "sent before a person approved"
    await press(button)
    await until(lambda: sim.sent, "the reply")
    await asyncio.sleep(2)
    assert len(sim.sent) == 1, sim.sent
    assert sim.sent[0]["chat_id"] == "555"
    assert sim.sent[0]["bot_path"] == "700001:made-up-token/sendMessage"
    say(f"1 ok: one reply after approval: {sim.sent[0]['text']}")

    # The same update again gets no second card or reply.
    before = len(buttons())
    await deliver(sim.message(555, 1, "Please help me.", date=now))
    await asyncio.sleep(3)
    assert len(buttons()) == before and len(sim.sent) == 1
    say("1b ok: a repeated message is not answered twice")

    # 2. The second bot answers with its own token.
    await deliver(sim.message(555, 1, "Hello second bot.", date=now), "700002")
    await press(await card("second bot"))
    await until(lambda: len(sim.sent) == 2, "the second bot's reply")
    assert sim.sent[1]["bot_path"] == "700002:made-up-token/sendMessage"
    say("2 ok: each bot sends with its own token")

    # 3. An edit while the reply waits: the old reply is not sent.
    await deliver(sim.message(556, 1, "Where is my order?", date=now))
    old = await card("before the edit")
    await deliver(sim.message(556, 1, "Sorry, I meant: where is my parcel?", date=now,
                              edit_date=now + 5))
    new = await card("after the edit")
    await press(old)
    await asyncio.sleep(4)
    assert len(sim.sent) == 2, f"the old reply was sent: {sim.sent[2:]}"
    await press(new)
    await until(lambda: len(sim.sent) == 3, "the new reply")
    await asyncio.sleep(2)
    assert len(sim.sent) == 3
    say("3 ok: the old reply was not sent, the new one was")

    cards = len(buttons())
    await deliver(sim.message(556, 1, "A later change.", date=now, edit_date=now + 9))
    await asyncio.sleep(4)
    say(f"3b edit of an answered message: cards raised = {len(buttons()) - cards}")

    # 4. Blocked while waiting, then back.
    await deliver(sim.message(557, 1, "A question.", date=now))
    waiting = await card("before the block")
    await deliver(sim.membership(557, "kicked", date=now + 10))
    await press(waiting)
    await asyncio.sleep(4)
    assert len(sim.sent) == 3, "sent to a person who blocked the bot"
    await deliver(sim.membership(557, "member", date=now + 20))
    await deliver(sim.message(557, 2, "I am back.", date=now + 30))
    await press(await card("after coming back"))
    await until(lambda: len(sim.sent) == 4, "the reply after coming back")
    say("4 ok: nothing to a person who blocked; answered after coming back")

    # 5. A rate limit: waits, then sends once.
    sim.fail_next = "rate_limit"
    attempts = sim.attempts
    await deliver(sim.message(558, 1, "Rate limited question.", date=now))
    await press(await card("rate limit"))
    await until(lambda: sim.attempts == attempts + 1, "the limited attempt")
    await asyncio.sleep(2)
    assert sim.attempts == attempts + 1 and len(sim.sent) == 4, "did not wait"
    await until(lambda: len(sim.sent) == 5, "the retry after the wait", 90)
    say("5 ok: waited retry_after, then sent once")

    # 6. No answer to a send: never sent again.
    sim.fail_next = "no_answer"
    attempts = sim.attempts
    await deliver(sim.message(559, 1, "Lost answer question.", date=now))
    await press(await card("no answer"))
    await until(lambda: sim.attempts == attempts + 1, "the unanswered attempt")
    await asyncio.sleep(45)
    assert sim.attempts == attempts + 1 and len(sim.sent) == 5, "an unknown send was repeated"
    say("6 ok: a send with no answer was not repeated (watched 45 s)")

    # 7. Opt-out words: no draft and no card.
    for user, word in ((560, "stop"), (561, "إلغاء"), (562, "/stop")):
        before = len(buttons())
        await deliver(sim.message(user, 1, word, date=now))
        await asyncio.sleep(5)
        extra = len(buttons()) - before
        say(f"7 opt-out {word!r}: cards raised = {extra}")
        seen.update(buttons())

    await runtime.store.add_opt_out_words(ctx, ("/stop",))
    before = len(buttons())
    await deliver(sim.message(563, 1, "/stop", date=now))
    await asyncio.sleep(5)
    assert len(buttons()) == before, "the organisation's own word did not opt out"
    say("7b ok: after the organisation adds '/stop', it opts out")

    # An edit that changes no word, while the reply waits.
    await deliver(sim.message(564, 1, "Same words.", date=now))
    first_card = await card("before the unchanged edit")
    cards = len(buttons())
    await deliver(sim.message(564, 1, "Same words.", date=now, edit_date=now + 9))
    await asyncio.sleep(5)
    say(f"8 unchanged edit: new cards = {len(buttons()) - cards}")
    sent = len(sim.sent)
    await press(first_card)
    await asyncio.sleep(4)
    say(f"8 unchanged edit: the first card still sends = {len(sim.sent) > sent}")

    await runtime.stop()
    server.shutdown()
    say("done")


def run(dsn_file: str) -> None:
    owner = Path(dsn_file).read_text(encoding="utf-8").strip()
    assert "test" in owner, "use a disposable test database"
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(main(owner, Path(folder) / "master.key"), loop_factory=factory)


@pytest.mark.skipif(not os.environ.get("TELEGRAM_E2E_DSN_FILE"),
                    reason="needs a disposable Postgres: TELEGRAM_E2E_DSN_FILE")
def test_a_webhook_reaches_one_approved_reply() -> None:
    run(os.environ["TELEGRAM_E2E_DSN_FILE"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run(sys.argv[1])
