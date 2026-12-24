"""The guide's first_reply.py, for the YouTube simulator.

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
import traceback
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg

from kazsocial import start
from kazsocial.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import registries_at_start
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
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
    PostgresMemberStore,
    PostgresOrgStore,
    PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (
    GrantId,
    Principal,
    PrincipalKind,
    RoleGrant,
    Scope,
    ScopeKind,
    TenantKind,
    TenantRequest,
)

from kazsocial_youtube_network.simulator import YouTubeSimulator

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
    drafted = 0

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            Stand.drafted += 1
            answer = {"message": {"role": "assistant",
                                  "content": f"A made-up answer {Stand.drafted}."},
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


async def build(owner: str, key_file: Path, sim: YouTubeSimulator):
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
    role = f"kazsocial_example_{secrets.token_hex(8)}"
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
    add_youtube(owner, str(tenant.id))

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
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "youtube.network": {
            "http": sim, "client_id": "made-up-client", "client_secret": "made-up-secret"}},
    ))
    network = runtime.registry.network("youtube.network")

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

    return SimpleNamespace(
        runtime=runtime, network=network, ctx=ctx, webhook_key=webhook_key, person=person,
        room=room, server=server, tenant=str(tenant.id), owner=owner, number=1)


def add_youtube(owner: str, tenant_id: str) -> None:
    """The guide's add_one."""
    modules = find_modules()
    with psycopg.connect(owner) as connection:

        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module(
            "youtube.network", load_registered(modules), modules, registries_at_start(modules),
            tenant_id, query, query=query, supplied={"youtube.automation.consent": "given"})


def rows(world, sql: str, args: tuple = ()):
    with psycopg.connect(world.owner) as connection:
        return connection.execute(sql, args).fetchall()


def buttons() -> list[str]:
    return [
        button["callback_data"]
        for card in Stand.cards if "reply_markup" in card
        for row in card["reply_markup"]["inline_keyboard"]
        for button in row if button["callback_data"].startswith("approve:")
    ]


async def new_button(seen: int):
    return await until(lambda: buttons()[seen] if len(buttons()) > seen else None)


async def press(world, data: str) -> None:
    world.number += 1
    await world.runtime.channels.receive_webhook(world.webhook_key, *_split(chat_update(
        world.number, callback_query={
            "id": f"press-{world.number}", "from": world.person, "data": data,
            "message": {"message_id": world.number, "chat": world.room, "date": 0},
        })))


async def settle(found, seconds: float = 20.0) -> bool:
    for _ in range(int(seconds * 10)):
        if found():
            return True
        await asyncio.sleep(0.1)
    return False


def words(world, comment_id: str):
    return rows(world, "select text from conv_interactions where external_id = %s", (comment_id,))


async def main(owner: str, key_file: Path) -> None:
    sim = YouTubeSimulator()
    sim.add_channel("UC-made-up", "madeup")
    world = await build(owner, key_file, sim)
    runtime, network, ctx = world.runtime, world.network, world.ctx
    failed: list[str] = []

    async def step(name: str, work) -> None:
        try:
            await asyncio.wait_for(work(), 60)
            print(f"PASS {name}", flush=True)
        except Exception as exc:
            failed.append(name)
            print(f"FAIL {name}: {type(exc).__name__}: {exc}", flush=True)
            traceback.print_exc()

    begun = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, begun.state, "made-up-code")
    print("connected", account.status, flush=True)
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, network_id="youtube.network",
    ))

    async def poll() -> None:
        await runtime.host.poll(ctx, account.id)

    await poll()  # the baseline
    await runtime.start()
    state: dict[str, str] = {}

    async def one_reply() -> None:
        state["first"] = sim.add_comment("UC-made-up", "nina", "A made-up question.")
        seen = len(buttons())
        await poll()
        data = await new_button(seen)
        assert sim.inserted == [], "sent before a person approved"
        await press(world, data)
        assert await settle(lambda: sim.inserted), "nothing was sent"
        await asyncio.sleep(2)
        await poll()
        await asyncio.sleep(2)
        assert len(sim.inserted) == 1, sim.inserted

    async def edit_reported() -> None:
        comment = sim.add_comment("UC-made-up", "omar", "Made-up words before the edit.")
        seen, sent = len(buttons()), len(sim.inserted)
        await poll()
        old = await new_button(seen)
        sim.edit(comment, "Made-up words after the edit.")
        await poll()
        await press(world, old)
        await asyncio.sleep(6)
        assert len(sim.inserted) == sent, f"the old reply was sent: {sim.inserted}"
        print("   stored after edit:", words(world, comment), "cards:", len(buttons()) - seen)

    async def edit_not_yet_polled() -> None:
        comment = sim.add_comment("UC-made-up", "sara", "Made-up words, edited later.")
        seen, sent = len(buttons()), len(sim.inserted)
        await poll()
        data = await new_button(seen)
        sim.edit(comment, "Made-up changed words.")
        await press(world, data)
        await asyncio.sleep(6)
        assert len(sim.inserted) == sent, f"the old reply was sent: {sim.inserted}"

    async def deleted_not_yet_polled() -> None:
        comment = sim.add_comment("UC-made-up", "huda", "Made-up words, deleted later.")
        seen, sent = len(buttons()), len(sim.inserted)
        await poll()
        data = await new_button(seen)
        sim.delete(comment)
        await press(world, data)
        assert await settle(lambda: words(world, comment) == [("",)]), words(world, comment)
        assert len(sim.inserted) == sent, sim.inserted

    async def held_not_sent() -> None:
        comment = sim.add_comment("UC-made-up", "adel", "Made-up words, held later.")
        seen, sent = len(buttons()), len(sim.inserted)
        await poll()
        data = await new_button(seen)
        sim.comments[comment]["status"] = "heldForReview"
        await press(world, data)
        await asyncio.sleep(6)
        assert len(sim.inserted) == sent, sim.inserted

    async def replies_pages_times_own() -> None:
        sim.page_size = 2
        at = sim.now()
        a = sim.add_comment("UC-made-up", "p1", "Made-up same time one.", at=at)
        b = sim.add_comment("UC-made-up", "p2", "Made-up same time two.", at=at)
        c = sim.add_comment("UC-made-up", "p3", "Made-up third.")
        r = sim.add_comment("UC-made-up", "p4", "Made-up reply in a thread.", parent=state["first"])
        own = sim.add_comment("UC-made-up", "UC-made-up", "Made-up own words.")
        await poll()
        for comment in (a, b, c, r):
            assert words(world, comment), f"{comment} was not stored"
        assert not words(world, own), "the channel's own comment was stored"
        sim.generation += 1  # every page token handed out so far is stale
        await poll()
        sim.page_size = 100

    async def stops() -> None:
        seen = len(buttons())
        en = sim.add_comment("UC-made-up", "stopper", "stop replying to me")
        ar = sim.add_comment("UC-made-up", "mutawaqif", "توقف عن الرد علي")
        await poll()
        await asyncio.sleep(8)
        flags = rows(world, "select * from information_schema.columns where table_name ="
                            " 'conv_people' and column_name = 'never_reply'")
        if flags:
            found = rows(world, "select network_user_id, never_reply from conv_people"
                                " where network_user_id in ('stopper', 'mutawaqif')") \
                if rows(world, "select 1 from information_schema.columns where table_name ="
                               " 'conv_people' and column_name = 'network_user_id'") else "?"
            print("   never_reply:", found)
        assert words(world, en) and words(world, ar)
        assert len(buttons()) == seen, f"{len(buttons()) - seen} cards for people who said stop"

    async def deleted_later() -> None:
        comment = sim.add_comment("UC-made-up", "layla", "Made-up words to be deleted.")
        await poll()
        assert words(world, comment)
        sim.delete(comment)
        before = network.config
        network.config = {**before, "now": time.time() + 25 * 3600}
        try:
            for _ in range(3):
                await poll()
        finally:
            network.config = before
        assert words(world, comment) == [("",)], words(world, comment)

    async def rate_and_quota() -> None:
        for name in ("rate_limited", "quota_out"):
            setattr(sim, name, True)
            try:
                await poll()
                raise AssertionError(f"{name}: the poll did not raise")
            except AssertionError:
                raise
            except Exception as exc:
                print("  ", name, type(exc).__name__, getattr(exc, "not_before", None))
            finally:
                setattr(sim, name, False)
        network._blocked_until = None

    async def token_expiry() -> None:
        sim.expired.update(token for token, _ in network._access.values())
        issued = sim._issued
        await poll()
        assert sim._issued == issued + 1, "the token was not renewed"

    async def lost_answer() -> None:
        comment = sim.add_comment("UC-made-up", "yara", "Made-up words, answer lost.")
        seen, sent = len(buttons()), len(sim.inserted)
        await poll()
        data = await new_button(seen)
        sim.drop_next_answer = True
        await press(world, data)
        assert await settle(lambda: len(sim.inserted) > sent), "nothing was sent"
        await asyncio.sleep(45)
        assert len(sim.inserted) == sent + 1, f"sent twice: {sim.inserted}"
        print("   publications:", rows(world, "select state, external_id from conv_publications"
                                             " order by created_at desc limit 1"), comment)

    async def revoked() -> None:
        live = [r[0] for r in rows(world, "select external_id from youtube_comments")]
        assert live, "nothing is tracked"
        sim.revoked.update(sim.tokens)
        network._access.clear()
        for _ in range(3):
            try:
                await poll()
            except Exception as exc:
                print("   after revocation:", type(exc).__name__, exc)
        left = rows(world, "select external_id from conv_interactions where text <> ''"
                           " and external_id = any(%s)", (live,))
        print("   accounts:", rows(world, "select status from conv_accounts"))
        print("   names kept:", rows(world, "select count(*) from conv_people"))
        assert not left, f"words kept after revocation: {left}"

    for name, work in (
        ("one approved reply", one_reply),
        ("edit reported by a poll: old reply not sent", edit_reported),
        ("edit not yet polled: old reply not sent", edit_not_yet_polled),
        ("deletion found at send time", deleted_not_yet_polled),
        ("held comment is not answered", held_not_sent),
        ("replies, pages, same time, own comments, stale token", replies_pages_times_own),
        ("public stop in English and Arabic", stops),
        ("deletion found by the recheck", deleted_later),
        ("rate limit and quota", rate_and_quota),
        ("expired access token", token_expiry),
        ("lost answer is not sent twice", lost_answer),
        ("revoked sign-in deletes stored words", revoked),
    ):
        await step(name, work)
    await runtime.stop()
    world.server.shutdown()
    print("FAILED:", failed)
    if failed:
        raise SystemExit(1)


def _split(update: tuple[dict[str, str], bytes]) -> tuple[dict[str, str], dict[str, str], bytes]:
    headers, body = update
    return headers, {}, body


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(),
                         Path(folder) / "master.key"))
