"""The guide's "from an empty database to one approved reply", for Matrix.

``python e2e.py owner.dsn``. The homeservers, the chat app and the model are
stand-ins on this machine. Nothing leaves it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import sys
import tempfile
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

import psycopg

from kazsocial import start
from kazsocial.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, ReplyWindow,
)
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.profiles.services.profiles import add_module, apply_profile, load_registered
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.adapters.vault import BuiltinVault
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore, PostgresOrgStore, PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (
    GrantId, Principal, PrincipalKind, RoleGrant, Scope, ScopeKind, TenantKind, TenantRequest,
)
from kazsocial_matrix_network.simulator import MatrixSimulator

HOOK_SECRET = "made-up-webhook-secret"
BOT_TOKEN = "made-up-bot-token"
REVIEWER = 4242
RESULTS: list[tuple[str, bool, str]] = []


class Connections:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class Stand(BaseHTTPRequestHandler):
    """The chat app and the local model, on 127.0.0.1."""

    cards: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            answer = {"message": {"role": "assistant", "content": "A made-up answer."},
                      "done": True}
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


def buttons() -> list[tuple[int, str]]:
    """(message id, approve payload) of each card, oldest first, without repeats."""
    seen: dict[str, int] = {}
    for number, card in enumerate(list(Stand.cards), 1):
        for row in (card.get("reply_markup") or {}).get("inline_keyboard", []):
            for button in row:
                data = button.get("callback_data", "")
                if data.startswith("approve:"):
                    seen.setdefault(data, number)
    return [(number, data) for data, number in seen.items()]


async def until(found, seconds: float = 45) -> bool:
    for _ in range(int(seconds * 10)):
        if found():
            return True
        await asyncio.sleep(0.1)
    return False


def note(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'} {name} {detail}", flush=True)


async def main(owner: str, key_file: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)

    role = f"kazsocial_example_{secrets.token_hex(8)}"
    password = secrets.token_hex(16)
    await prepare_runtime_role(migrator, role, password)
    connections.values["secret://app"] = f"{owner} user={role} password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})

    tenants = PostgresTenantStore({
        "database": PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections})})
    tenant = await tenants.create_tenant(TenantRequest(
        name="Made Up Co", name_ar="شركة وهمية", slug="made-up", kind=TenantKind.COMPANY,
        owner_email="owner@example.test"))

    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant.id), written.append)
    await migrator.execute(written[0])

    # The guide's add_one, as printed.
    modules = find_modules()
    with psycopg.connect(owner) as connection:
        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module(
            "matrix.network", load_registered(modules), modules, registries_at_start(modules),
            str(tenant.id), query, query=query)

    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="matrix")
    person = await users.find_by_email("owner@example.test")
    first = await members.member_for_user(ctx, person.id)
    admin = Context(tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="matrix")
    workspace = await org.create_workspace(admin, "Main", name_ar="الرئيسي")
    ctx = ctx.in_workspace(workspace.id)
    person = await users.create_user("reviewer@example.test", "Reviewer", Locale.EN)
    member = await members.add_member(
        admin, person.id, email=person.email, display_name="Reviewer")
    reviewer = await roles.role_by_key(ctx, "reviewer")
    await roles.grant(admin, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
        role_id=reviewer.id, scope=Scope(ScopeKind.TENANT)))

    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(BOT_TOKEN), purpose="channel")
    hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")

    sim = MatrixSimulator()
    alpha, beta = sim.server("alpha.test"), sim.server("beta.test")
    http = PinnedHttpClient()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2, poll_s=10,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "matrix.network": {"http": sim}}))
    network = runtime.registry.network("matrix.network")

    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()}))
    webhook_key = connection.settings["webhook_key"]
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member.id)
    who = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    chat = {"id": REVIEWER, "type": "private"}
    updates = [0]

    async def telegram(**payload) -> None:
        updates[0] += 1
        await runtime.channels.receive_webhook(
            webhook_key, {"x-telegram-bot-api-secret-token": HOOK_SECRET}, {},
            json.dumps({"update_id": updates[0], **payload}).encode())

    await telegram(message={"message_id": 1, "date": 0, "chat": chat, "from": who,
                            "text": f"/link {code}"})

    accounts = {}
    for home, host in ((alpha, "alpha.test"), (beta, "beta.test")):
        user, token = f"@desk:{host}", f"made-up-token-{host}"
        home.account(user, token)
        account = ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=workspace.id,
            network=NetworkId("matrix.network"), external_id=user, handle=user,
            status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
            reply_window=ReplyWindow.NONE)
        await runtime.store.save_account(ctx, account)
        ref = await vault.put(
            ctx, f"matrix-{host.replace('.', '-')}",
            SecretValue(json.dumps({"homeserver": f"https://{host}", "token": token})),
            purpose="network")
        await network.save_token_ref(ctx, account.id, ref.uri())
        accounts[host] = account

    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer direct messages", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.send_private",
        approval=FlowApproval.AUTOMATIC, network_id="matrix.network",
        interaction_kind="matrix.private_note"))

    await runtime.start()
    note("both accounts are polled by the runtime",
         await until(lambda: alpha.syncs >= 1 and beta.syncs >= 1),
         f"syncs={alpha.syncs},{beta.syncs}")
    await asyncio.sleep(1)

    def show(label: str) -> None:
        """What the database holds, read as the owner."""
        with psycopg.connect(owner) as c:
            for sql in (
                "select state, detail from conv_publications order by created_at desc limit 3",
                "select status, count(*) from conv_intake_work group by status",
                "select cursor, last_error_code from conv_intake_cursors",
            ):
                try:
                    print(f"  [{label}] {sql.split(' from ')[1].split()[0]}: {c.execute(sql).fetchall()}")
                except psycopg.Error as exc:
                    c.rollback()
                    print(f"  [{label}] {exc}".strip())

    async def card(home, room, who_, text, seconds=45):
        before = len(buttons())
        event = home.say(room, who_, text)
        got = await until(lambda: len(buttons()) > before, seconds)
        return event, (buttons()[before] if got else None)

    async def press(button) -> None:
        number, data = button
        await telegram(callback_query={
            "id": f"press-{updates[0]}", "from": who, "data": data,
            "message": {"message_id": number, "chat": chat, "date": 0}})

    async def two_polls(home) -> None:
        target = home.syncs + 2
        await until(lambda: home.syncs >= target, 40)
        await asyncio.sleep(2)

    async def room_of(home, host, name):
        person_ = f"@{name}:{host}"
        room = home.open_direct(person_, f"@desk:{host}")
        await until(lambda: f"@desk:{host}" in home.rooms[room]["members"], 30)
        return room, person_

    # 1. One message, one approval, one reply.
    room, sam = await room_of(alpha, "alpha.test", "sam")
    _event, button = await card(alpha, room, sam, "Hello, a made-up question.")
    note("the poller fetched a message and a card came", button is not None)
    note("nothing sent before approval", alpha.sends == [], str(len(alpha.sends)))
    if button:
        await press(button)
        await until(lambda: len(alpha.sends) == 1, 30)
    note("one reply after approval", len(alpha.sends) == 1, str(alpha.sends))
    show("first")

    # 2. An edit while the reply waits.
    count = len(alpha.sends)
    event, old = await card(alpha, room, sam, "A second made-up question.")
    note("second card", old is not None)
    cards = len(buttons())
    alpha.edit(room, sam, event, "The second question, changed.")
    await two_polls(alpha)
    if old:
        await press(old)
        await asyncio.sleep(8)
    note("the old reply is not sent after an edit", len(alpha.sends) == count, str(len(alpha.sends)))
    fresh = await until(lambda: len(buttons()) > cards, 30)
    note("the edited words get a new card", fresh)
    if fresh:
        await press(buttons()[cards])
        await until(lambda: len(alpha.sends) == count + 1, 30)
    note("an answer to the edited words is sent once", len(alpha.sends) == count + 1,
         str(len(alpha.sends)))

    # 3. A redaction while the reply waits.
    count = len(alpha.sends)
    event, button = await card(alpha, room, sam, "Third made-up question.")
    alpha.redact(room, sam, event)
    await two_polls(alpha)
    if button:
        await press(button)
        await asyncio.sleep(8)
    note("a redacted message is not answered", button is not None and len(alpha.sends) == count)

    # 4. Leaving the room while the reply waits.
    room_b, lee = await room_of(alpha, "alpha.test", "lee")
    count = len(alpha.sends)
    _event, button = await card(alpha, room_b, lee, "A made-up question before leaving.")
    alpha.leave(room_b, lee)
    await two_polls(alpha)
    if button:
        await press(button)
        await asyncio.sleep(8)
    note("nothing sent after the person left", button is not None and len(alpha.sends) == count)
    show("leave")

    # 5. Opt-out words, English and Arabic.
    for name, word in (("kim", "stop"), ("nour", "توقف")):
        other, person_ = await room_of(alpha, "alpha.test", name)
        _event, button = await card(alpha, other, person_, word, 25)
        _event, later = await card(alpha, other, person_, "Another made-up message.", 25)
        note(f"opt-out word {word}: no card for it or after it", button is None and later is None)

    # 6. An encrypted room.
    hidden = alpha.open_direct("@enc:alpha.test", "@desk:alpha.test", encrypted=True)
    await two_polls(alpha)
    note("an encrypted room is not joined",
         "@desk:alpha.test" not in alpha.rooms[hidden]["members"])

    # 7. The second homeserver, then a rate limit and a refused token there.
    room_c, ari = await room_of(beta, "beta.test", "ari")
    _event, button = await card(beta, room_c, ari, "A made-up question on beta.")
    if button:
        await press(button)
        await until(lambda: len(beta.sends) == 1, 30)
    note("the second homeserver gets its own reply",
         len(beta.sends) == 1 and beta.sends[0]["room"] == room_c)

    beta.faults.append("sync_429")
    _event, button = await card(beta, room_c, ari, "Asked during a rate limit.", 60)
    note("a message still arrives after a rate-limited sync", button is not None)

    beta.forget_tokens()
    _event, button = await card(beta, room_c, ari, "Asked after the token was refused.", 60)
    note("a message still arrives after a refused sync token", button is not None)

    # 8. A rate-limited send.
    count = len(beta.sends)
    _event, button = await card(beta, room_c, ari, "Its send is rate limited.", 60)
    beta.faults.append("send_429")
    if button:
        await press(button)
        await until(lambda: len(beta.sends) > count, 90)
        await asyncio.sleep(3)
    note("a rate-limited send goes once, later", len(beta.sends) == count + 1,
         str(len(beta.sends) - count))
    show("send 429")

    # 9. A send whose answer never arrives.
    count, calls = len(beta.sends), len(sim.calls)
    _event, button = await card(beta, room_c, ari, "Its answer is lost.", 60)
    beta.faults.append("lose_send")
    if button:
        await press(button)
        await until(lambda: len(beta.sends) > count, 30)
        await asyncio.sleep(100)
    note("a lost answer does not send twice", len(beta.sends) == count + 1,
         str(len(beta.sends) - count))
    puts = [c for c in sim.calls[calls:] if c.startswith("PUT")]
    note("the send request was made once", len(puts) == 1, str(len(puts)))
    show("lost answer")
    with psycopg.connect(owner) as c:
        newest = c.execute(
            "select state, external_id from conv_publications order by created_at desc limit 1"
        ).fetchone()
    note("reconcile recorded the lost send as published",
         bool(newest and newest[0] == "published" and newest[1]), str(newest))

    await runtime.stop()
    server.shutdown()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(main(
            Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(folder) / "master.key"))
    bad = [name for name, ok, _ in RESULTS if not ok]
    print(f"end to end: {len(RESULTS) - len(bad)} passed, {len(bad)} failed: {bad}")
    sys.exit(1 if bad or not RESULTS else 0)
