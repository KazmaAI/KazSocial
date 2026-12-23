"""From an empty database to one approved WhatsApp reply, then the awkward cases.

Run it as:  python end_to_end.py owner.dsn   (the DSN of an empty, disposable Postgres).
It follows scripts/first_reply.py. Meta, the chat app and the model are stand-ins
on 127.0.0.1. Nothing leaves the machine.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from kazmax import start
from kazmax.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.i18n import Locale
from kazmax.kernel.ids import new_id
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
from kazmax_whatsapp_network.simulator import WhatsappSimulator

HOOK_SECRET = "made-up-webhook-secret"
BOT_TOKEN = "made-up-bot-token"
REVIEWER = 4242
NETWORK = "wacloud.network"
META = WhatsappSimulator()


class Connections:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class Stand(BaseHTTPRequestHandler):
    """Meta's send endpoint, the chat app and the local model, on 127.0.0.1."""

    cards: list[dict] = []
    prompts: list[str] = []

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/200/messages"):
            answer = META.accept(body)
        elif self.path == "/api/chat":
            Stand.prompts.append(json.dumps(body, ensure_ascii=False))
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


def buttons() -> list[str]:
    return [
        button["callback_data"]
        for card in Stand.cards if "reply_markup" in card
        for row in card["reply_markup"]["inline_keyboard"]
        for button in row if button.get("callback_data", "").startswith("approve:")
    ]


async def until(found, seconds: float = 30.0):
    for _ in range(int(seconds * 10)):
        value = found()
        if value:
            return value
        await asyncio.sleep(0.1)
    return None


async def rows(migrator, tenant, sql: str) -> object:
    database = migrator

    async def work(session):
        return [dict(row) for row in await session.fetch_all(sql, ())]

    return await database.read(tenant, work)


async def main(owner: str, key_file: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)
    password = secrets.token_hex(16)
    await prepare_runtime_role(migrator, "kazmax_app", password)
    connections.values["secret://app"] = f"{owner} user=kazmax_app password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})
    owner_database = PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections})
    tenants = PostgresTenantStore({"database": owner_database})
    tenant = await tenants.create_tenant(TenantRequest(
        name="Made Up Co", name_ar="شركة وهمية", slug="made-up", kind=TenantKind.COMPANY,
        owner_email="owner@example.test",
    ))

    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant.id), written.append,
    )
    await migrator.execute(written[0])

    # add_module, with the owner's connection, as the guide's "python database" block.
    import psycopg

    with psycopg.connect(owner) as connection:
        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module(
            NETWORK, profiles, started.modules, started.registries, str(tenant.id), query,
            query=query, supplied={"wacloud.contact.email": "person@example.test"},
        )
    print("module added")

    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="whatsapp")
    person = await users.find_by_email("owner@example.test")
    first = await members.member_for_user(ctx, person.id)
    admin = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="whatsapp")
    workspace = await org.create_workspace(admin, "Main", name_ar="الرئيسي")
    ctx = ctx.in_workspace(workspace.id)
    person = await users.create_user("reviewer@example.test", "Reviewer", Locale.EN)
    member = await members.add_member(
        admin, person.id, email=person.email, display_name="Reviewer")
    reviewer = await roles.role_by_key(ctx, "reviewer")
    await roles.grant(admin, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
        role_id=reviewer.id, scope=Scope(ScopeKind.TENANT),
    ))

    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(BOT_TOKEN), purpose="channel")
    hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")
    app_secret = await vault.put(
        ctx, "wa-app-secret", SecretValue(META.app_secret), purpose="channel")
    access = await vault.put(ctx, "wa-token", SecretValue("made-up-access"), purpose="channel")

    http = PinnedHttpClient()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={
            "channel.telegram": {"base_url": stand},
            NETWORK: {"base_url": stand, "verify_token": "made-up-verify"},
        },
    ))
    network = runtime.registry.network(NETWORK)

    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    webhook_key = connection.settings["webhook_key"]
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member.id)
    chat_person = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": REVIEWER, "type": "private"}

    async def chat(number: int, **payload: object) -> None:
        await runtime.channels.receive_webhook(
            webhook_key, {"x-telegram-bot-api-secret-token": HOOK_SECRET}, {},
            json.dumps({"update_id": number, **payload}).encode(),
        )

    await chat(1, message={
        "message_id": 1, "date": 0, "chat": room, "from": chat_person, "text": f"/link {code}"})
    print("linked")

    account = ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=workspace.id, network=NetworkId(NETWORK),
        external_id="200", handle="made-up-business", status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc), reply_window=ReplyWindow.TIMED,
        webhook_secret_ref=app_secret.id,
    )
    await runtime.store.save_account(ctx, account)
    await network.save_token_ref(ctx, account.id, access.uri())
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.send_private",
        approval=FlowApproval.AUTOMATIC, network_id=NETWORK,
    ))
    await runtime.start()

    print("challenge:", await network.accept_challenge({
        "hub.mode": "subscribe", "hub.verify_token": "made-up-verify", "hub.challenge": "31337"}))

    async def deliver(*values: dict, note: str = "") -> None:
        headers, body = META.signed(*values)
        try:
            returned = await runtime.host.webhook(ctx, account.id, headers, body)
            recorded = await network.record_statuses(ctx, account.id, headers, body)
            print(f"webhook {note}: returned {returned}, statuses {recorded}")
        except Exception as exc:
            print(f"webhook {note}: {type(exc).__name__}: {exc}")

    async def approve(number: int) -> None:
        await chat(number, callback_query={
            "id": f"press-{number}", "from": chat_person, "data": buttons()[-1],
            "message": {"message_id": number, "chat": room, "date": 0},
        })

    async def report(title: str) -> None:
        print(f"-- {title}: cards={len(buttons())} sent={len(META.sent)}")
        for name, sql in (
            ("runs", "select status, count(*) from flow_runs group by status"),
            ("publications", "select state, detail from conv_publications"),
        ):
            try:
                print("  ", name, await rows(database, ctx, sql))
            except Exception as exc:
                print("  ", name, type(exc).__name__, str(exc)[:200])

    now = int(time.time())
    # 1. A signed webhook, a person approves, one reply goes out.
    await deliver(META.message("wamid.in-1", now, "Is the shop open?"), note="first message")
    await until(buttons)
    print("model saw the customer's words:", any("Is the shop open?" in p for p in Stand.prompts))
    print("card sent; sends so far:", len(META.sent))
    await approve(2)
    await until(lambda: META.sent)
    await asyncio.sleep(1)
    print("replied:", META.sent and META.sent[0]["text"]["body"], "to", META.sent and META.sent[0].get("to"))
    await report("after approval")

    # 2. The send was accepted; delivery then fails.
    effect = META.sent[0]["biz_opaque_callback_data"] if META.sent else ""
    await deliver(META.status("wamid.out-1", "failed", effect, 131026), note="failed status")
    print("failed deliveries:", [
        (item.external_id, item.error_code)
        for item in await network.failed_deliveries(ctx, account.id)])
    print("reconcile:", (await network.reconcile(ctx, account.id, effect)).outcome.value)
    await report("after failed status")

    # 3. Opt-out, then a new message from the same person.
    await deliver(META.message("wamid.in-2", now + 1, "STOP"), note="opt-out")
    before = len(buttons())
    await deliver(META.message("wamid.in-3", now + 2, "Hello again"), note="after opt-out")
    await asyncio.sleep(5)
    print("new cards after opt-out:", len(buttons()) - before)
    await report("after opt-out")

    # 4. A message older than the window.
    before = len(buttons())
    await deliver(
        META.message("wamid.old", now - 90_000, "Old question", sender="15550000003"),
        note="old message")
    await asyncio.sleep(5)
    print("new cards for a closed window:", len(buttons()) - before)

    print("  runs:", await rows(database, ctx, "select * from flow_runs"))
    print("  blocked:", await rows(database, ctx,
          "select external_user_id, blocked_us from conv_people order by external_user_id"))
    # A control: a fresh person's message does raise a card, so silence above means refusal.
    before = len(buttons())
    await deliver(META.message("wamid.ctl", now, "Control", sender="15550000009"), note="control")
    await asyncio.sleep(8)
    print("new cards for the control:", len(buttons()) - before)
    print("model saw the control's words:", any('"Control' in p or "Control" in p for p in Stand.prompts))
    print("stored while waiting:", await rows(database, ctx,
          "select external_id, text, text_expires_at from conv_interactions "
          "where external_id = 'wamid.ctl'"))

    # 5. A deletion by the person.
    await deliver(META.message("wamid.in-4", now + 3, "Delete me", sender="15550000004"), note="to delete")
    await deliver(META.message(
        "wamid.in-5", now + 4, sender="15550000004", kind="revoke",
        revoke={"original_message_id": "wamid.in-4"}), note="revoke")
    print("  tombstones:", await rows(database, ctx,
          "select external_id, subject, kind from conv_network_deletions"))

    # 6. A body naming a second business number, as Meta may batch.
    await deliver(
        META.message("wamid.in-6", now + 5, "For number one", sender="15550000005"),
        META.value("999", messages=[{
            "from": "15550000006", "id": "wamid.other", "timestamp": str(now),
            "type": "text", "text": {"body": "For number two"}}]),
        note="two numbers in one body")
    # 7. A forged signature.
    headers, body = META.signed(META.message("wamid.forged", now, "forged"))
    print("forged returned:", await runtime.host.webhook(ctx, account.id, headers, body + b" "))
    await asyncio.sleep(3)
    await report("end")
    await runtime.stop()
    server.shutdown()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    sys.stdout.reconfigure(encoding="utf-8")
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(
            main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(folder) / "master.key"),
            loop_factory=factory,
        )
