"""From an empty database to one approved reply.

Run it as:  python first_reply.py owner.dsn

``owner.dsn`` is a file that holds one libpq connection string in keyword form
(``host=... port=... dbname=... user=... password=...``) for the owner of an
empty Postgres database that has pgvector. The network, the chat app and the
model are simulators on this machine. Nothing leaves it.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from kazmax import start
from kazmax.composition import RuntimeNeeds, build_runtime
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId, WorkspaceId, new_id
from kazmax.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazmax.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazmax.modules.models.adapters.ollama import OllamaProvider
from kazmax.modules.networks.x.adapters.simulator import FakeX
from kazmax.modules.networks.x.ports import XPostRef
from kazmax.modules.networks.x.services.mentions import XMentionService
from kazmax.modules.profiles.services.profiles import apply_profile, load_registered
from kazmax.modules.security.adapters.http import PinnedHttpClient
from kazmax.modules.security.adapters.vault import BuiltinVault
from kazmax.modules.security.ports import SecretValue
from kazmax.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator

HOOK_SECRET = "made-up-webhook-secret"
BOT_TOKEN = "made-up-bot-token"
REVIEWER = 4242


class Connections:
    """Where the database connection strings are kept. Replace it with yours."""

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


def chat_update(number: int, **payload: object) -> tuple[dict[str, str], bytes]:
    """One signed update from the chat app."""
    headers = {"x-telegram-bot-api-secret-token": HOOK_SECRET}
    return headers, json.dumps({"update_id": number, **payload}).encode()


async def until(found):
    """Wait, at most thirty seconds, for *found* to answer."""
    for _ in range(300):
        value = found()
        if value:
            return value
        await asyncio.sleep(0.1)
    raise TimeoutError("The approval card did not arrive.")


async def main(owner: str, key_file: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    # 1. The database: migrations and rules, as the owner.
    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)

    # 2. The role the runtime uses. Row security holds only for a role like this.
    password = secrets.token_hex(16)
    exists = await migrator.fetch_text("select 1 from pg_roles where rolname = 'kazmax_app'")
    change = "alter" if exists == "1" else "create"
    for statement in (
        f"{change} role kazmax_app login password '{password}' nosuperuser nobypassrls",
        "grant usage on schema public to kazmax_app",
        "grant select, insert, update, delete on all tables in schema public to kazmax_app",
        "grant execute on all functions in schema public to kazmax_app",
    ):
        await migrator.execute(statement)
    connections.values["secret://app"] = f"{owner} user=kazmax_app password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})

    # 3. TEMPORARY, raw SQL: no public call writes these rows yet.
    tenant, workspace, user, member, role = (uuid4() for _ in range(5))
    for statement in (
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'made-up', 'Made Up Co', 'شركة وهمية', 'company')",
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'main', 'Main', 'الرئيسي')",
        "insert into users (id, email, email_folded) values "
        f"('{user}', 'reviewer@example.test', 'reviewer@example.test')",
        "insert into members (id, tenant_id, user_id, status) values "
        f"('{member}', '{tenant}', '{user}', 'active')",
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'reviewer', 'Reviewer', 'المراجع')",
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{uuid4()}', '{tenant}', '{role}', 'approval.decide')",
        "insert into member_roles (id, tenant_id, member_id, role_id) values "
        f"('{uuid4()}', '{tenant}', '{member}', '{role}')",
    ):
        await migrator.execute(statement)

    # 4. The organisation's profile: which modules and options are on.
    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant), written.append,
    )
    await migrator.execute(written[0])
    ctx = Context(
        tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="first-reply", workspace_id=WorkspaceId(workspace),
    )

    # 5. Secrets, sealed in the database under a key that stays in a local file.
    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(BOT_TOKEN), purpose="channel")
    hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")

    # 6. The runtime, and each adapter's own configuration. A real deployment
    #    puts the platform's host here, such as https://api.telegram.org.
    http = PinnedHttpClient()
    api = FakeX()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "x.network": {"api": api}},
    ))
    network = runtime.registry.network("x.network")
    network.config.update({
        "store": runtime.store, "journal": runtime.journal, "flows": runtime.flows,
    })

    # 7. The staff connection, and the reviewer linked through it.
    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    webhook_key = connection.settings["webhook_key"]  # shown once: put it in the webhook URL
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member)
    person = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": REVIEWER, "type": "private"}
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(1, message={
        "message_id": 1, "date": 0, "chat": room, "from": person, "text": f"/link {code}",
    })))
    print("linked")

    # 8. The network account and one flow.
    await api.sim_seed_account(ctx, "madeup")
    begun = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, begun.state, "made-up-code")
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, network_id="x.network",
    ))

    # 9. Start the worker. One message in: the flow drafts, the governor asks,
    #    and a card goes to the reviewer.
    await runtime.start()
    post = await api.sim_inject_post(ctx, "sam", "A made-up post.")
    await api.sim_inject_mention(
        ctx, account.id, "nina", "Please help, @madeup.", in_reply_to=XPostRef(str(post.id)))
    mentions = XMentionService(api, None, None, None, None, None, None, runtime.store)
    await mentions.poll(ctx, account.id)

    def approve_button() -> str | None:
        return next((
            button["callback_data"]
            for card in Stand.cards if "reply_markup" in card
            for row in card["reply_markup"]["inline_keyboard"]
            for button in row if button["callback_data"].startswith("approve:")
        ), None)

    press = await until(approve_button)
    assert await api.sim_published(ctx, account.id) == (), "sent before a person approved"
    print("card sent; nothing published yet")

    # 10. One press, one reply.
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(2, callback_query={
        "id": "made-up-press", "from": person, "data": press,
        "message": {"message_id": 2, "chat": room, "date": 0},
    })))
    for _ in range(300):
        published = await api.sim_published(ctx, account.id)
        if published:
            break
        await asyncio.sleep(0.1)
    await runtime.stop()
    assert len(published) == 1, published
    print(f"replied: {published[0].text}")
    server.shutdown()


def _split(update: tuple[dict[str, str], bytes]) -> tuple[dict[str, str], dict[str, str], bytes]:
    """receive_webhook takes the headers, the query and the body."""
    headers, body = update
    return headers, {}, body


if __name__ == "__main__":
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(
            main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(folder) / "master.key"),
            loop_factory=factory,
        )
