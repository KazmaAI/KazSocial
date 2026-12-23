"""From an empty database to one approved Reddit reply, then the source comment deleted.

Run it as:  python examples/reddit/e2e.py owner.dsn <docker container of that database>

Adapted from scripts/first_reply.py. Reddit, the chat app and the model are
simulators; every word is made up.
"""
from __future__ import annotations

import asyncio
import json
import secrets
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from kazmax import start
from kazmax.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.i18n import Locale
from kazmax.kernel.ids import new_id
from kazmax.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazmax.modules.conversations.ports import AccountStatus, ConnectedAccount, ConnectedAccountId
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
    PostgresMemberStore,
    PostgresOrgStore,
    PostgresTenantStore,
)
from kazmax.modules.tenancy.ports import (
    GrantId,
    Principal,
    PrincipalKind,
    RoleGrant,
    Scope,
    ScopeKind,
    TenantKind,
    TenantRequest,
)
from kazmax_reddit_network.simulator import RedditSimulator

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
    paths: list[str] = []

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            seen = "zebrafinch" in json.dumps(body)
            said = "About your zebrafinch order" if seen else "About your question"
            answer = {"message": {"role": "assistant", "content": f"{said}: a made-up answer."},
                      "done": True}
        else:
            Stand.cards.append(body)
            Stand.paths.append(self.path.rsplit("/", 1)[-1])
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


async def main(owner: str, key_file: Path, container: str) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    # 1. The database: migrations and rules, as the owner.
    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)

    # 2. The role the runtime uses. Row security holds only for a role like this.
    #    A role belongs to the whole Postgres server, so this example makes one of
    #    its own and never changes another installation's. Drop it when you are
    #    done. A real installation keeps one name and one password.
    role = f"kazmax_example_{secrets.token_hex(8)}"
    password = secrets.token_hex(16)
    await prepare_runtime_role(migrator, role, password)
    connections.values["secret://app"] = f"{owner} user={role} password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})

    # 3. The organisation and its first member, who owns it. Only the database's
    #    owner may create one.
    tenants = PostgresTenantStore({
        "database": PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections}),
    })
    tenant = await tenants.create_tenant(TenantRequest(
        name="Made Up Co", name_ar="شركة وهمية", slug="made-up", kind=TenantKind.COMPANY,
        owner_email="owner@example.test",
    ))

    # 4. The organisation's profile: which modules and options are on.
    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant.id), written.append,
    )
    await migrator.execute(written[0])
    import psycopg

    def add() -> None:
        with psycopg.connect(owner) as connection:
            def query(sql: str) -> str:
                value = connection.execute(sql).fetchone()[0]
                return value if isinstance(value, str) else json.dumps(value)

            add_module(
                "reddit.network", profiles, started.modules, started.registries, str(tenant.id),
                query, query=query, supplied={"reddit.contact.email": "ops@example.com"},
            )

    add()

    # From here the runtime's role does everything. The owner adds a workspace
    # and a second person, who reviews.
    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="first-reply")
    person = await users.find_by_email("owner@example.test")
    first = await members.member_for_user(ctx, person.id)
    admin = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="first-reply")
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

    # 5. Secrets, sealed in the database under a key that stays in a local file.
    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(BOT_TOKEN), purpose="channel")
    hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")

    # 6. The runtime, and each adapter's own configuration. A real deployment
    #    puts the platform's host here, such as https://api.telegram.org.
    http = PinnedHttpClient()
    sim = RedditSimulator()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "reddit.network": {
            "http": sim, "reddit.client_id": "made-up-client",
            "reddit.user_agent": "kazmax-e2e/0.1 (made up)",
        }},
    ))
    network = runtime.registry.network("reddit.network")

    # 7. The staff connection, and the reviewer linked through it.
    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    webhook_key = connection.settings["webhook_key"]  # shown once: put it in the webhook URL
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member.id)
    person = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": REVIEWER, "type": "private"}
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(1, message={
        "message_id": 1, "date": 0, "chat": room, "from": person, "text": f"/link {code}",
    })))
    print("linked")

    # 8. The network account, its credentials and one flow.
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id, network="reddit.network",
        external_id="t2_org", handle=sim.handle, status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    await runtime.store.save_account(ctx, account)
    await network.save_credentials(
        ctx, account.id, SecretValue("made-up-client-secret"), SecretValue("made-up-refresh"))
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, network_id="reddit.network",
    ))

    def approve_buttons() -> list[str]:
        return [
            button["callback_data"]
            for card in Stand.cards if "reply_markup" in card
            for row in card["reply_markup"]["inline_keyboard"]
            for button in row if button["callback_data"].startswith("approve:")
        ]

    async def press(number: int, data: str) -> None:
        await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(number, callback_query={
            "id": f"made-up-press-{number}", "from": person, "data": data,
            "message": {"message_id": 2, "chat": room, "date": 0},
        })))

    def dump() -> list[str]:
        """Every row of the database that holds the marker word, by table."""
        out = subprocess.run(
            ["docker", "exec", container, "pg_dump", "-U", "postgres", "--data-only", "kazmax_test"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8", "replace")
        table, found = "", []
        for line in out.splitlines():
            if line.startswith("COPY "):
                table = line.split()[1]
            elif "zebrafinch" in line.lower():
                found.append(table)
        return found

    # 9. One mention, polled. A card goes to the reviewer; nothing is sent.
    await runtime.start()
    source = sim.inject(f"u/{sim.handle} Please help with my zebrafinch order.")
    await runtime.host.poll(ctx, account.id)
    await runtime.host.poll(ctx, account.id)
    first = (await until(approve_buttons))
    await asyncio.sleep(1)
    assert len(approve_buttons()) == 1, approve_buttons()
    assert sim.sent == [], "sent before a person approved"
    print("card sent; nothing published yet")
    print("words held before approval in:", sorted(set(dump())))

    # 10. One press, one reply.
    await press(2, first[0])
    await until(lambda: sim.sent)
    await asyncio.sleep(2)
    await runtime.host.poll(ctx, account.id)
    await asyncio.sleep(2)
    assert len(sim.sent) == 1, sim.sent
    print("replied:", json.dumps(sim.sent[0]["body"]), "to", sim.sent[0]["parent_id"] == source)
    print("words held after the reply in:", sorted(set(dump())))

    # 11. The source comment is deleted. Every stored copy of its words goes.
    sim.delete(source)
    await runtime.host.poll(ctx, account.id)
    await asyncio.sleep(3)
    await runtime.host.poll(ctx, account.id)
    print("words held after the deletion in:", sorted(set(dump())))
    print("chat cards that still quote it:", sum("zebrafinch" in json.dumps(c) for c in Stand.cards))
    assert dump() == []

    # 12. A second comment is deleted while its card waits: nothing may be sent.
    other = sim.inject(f"u/{sim.handle} my zebrafinch parcel is late.")
    await runtime.host.poll(ctx, account.id)
    await until(lambda: len(approve_buttons()) > 1)
    sim.delete(other)
    await runtime.host.poll(ctx, account.id)
    await press(3, approve_buttons()[1])
    await asyncio.sleep(4)
    assert len(sim.sent) == 1, sim.sent
    print("deleted before approval: nothing sent; words held in:", sorted(set(dump())))

    # 13. An edit before approval: the old words go, and a new card is asked for.
    third = sim.inject(f"u/{sim.handle} where is my zebrafinch refund?")
    await runtime.host.poll(ctx, account.id)
    await until(lambda: len(approve_buttons()) > 2)
    sim.edit(third, "u/madeup_org where is my parcel?")
    await runtime.host.poll(ctx, account.id)
    await asyncio.sleep(3)
    print("after an edit, words held in:", sorted(set(dump())), "cards:", len(approve_buttons()))
    sim.delete(third)
    await runtime.host.poll(ctx, account.id)
    await asyncio.sleep(3)
    print("edited then deleted, words held in:", sorted(set(dump())))
    print("chat app calls:", sorted(set(Stand.paths)))
    await runtime.stop()
    server.shutdown()


def _split(update: tuple[dict[str, str], bytes]) -> tuple[dict[str, str], dict[str, str], bytes]:
    """receive_webhook takes the headers, the query and the body."""
    headers, body = update
    return headers, {}, body


if __name__ == "__main__":
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(
            main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(folder) / "master.key",
                 sys.argv[2]),
            loop_factory=factory,
        )
