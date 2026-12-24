"""From an empty database through the whole runtime, with the made-up Instagram.

Built on the developer guide's "From an empty database to one approved reply".
Run it as:  python e2e.py owner.dsn   It prints PASS or FAIL for each scenario and goes on.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import secrets
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

import psycopg

from kazsocial import start
from kazsocial.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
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
from kazsocial.modules.security.ports import SecretValue, sign_request_headers
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore, PostgresOrgStore, PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (
    GrantId, Principal, PrincipalKind, RoleGrant, Scope, ScopeKind, TenantKind, TenantRequest,
)
from kazsocial_instagram_network.adapters.network import DELETION_SCHEME
from kazsocial_instagram_network.simulator import (
    InstagramSimulator, comment, delivery, edit, message,
)

HOOK = "made-up-webhook-secret"
APP_SECRET = "made-up-app-secret"
VERIFY = "made-up-verify-token"
RESULTS: list[str] = []


def report(name: str, good: bool, detail: object = "") -> None:
    line = f"{'PASS' if good else 'FAIL'} {name} :: {detail}"
    RESULTS.append(line)
    print(line, flush=True)


class Connections:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class Stand(BaseHTTPRequestHandler):
    """The chat app and the local model, on 127.0.0.1."""

    cards: list[dict] = []
    answers = 0
    disclose = True

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            Stand.answers += 1
            answer = {"message": {
                "role": "assistant",
                "content": f"This is {'an automated' if Stand.disclose else 'our'} reply, number {Stand.answers}.",
            }, "done": True}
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


def buttons(chat: int) -> list[str]:
    """Every approve button sent to one reviewer, oldest first."""
    return [
        button["callback_data"]
        for card in Stand.cards if "reply_markup" in card and str(card.get("chat_id")) == str(chat)
        for row in card["reply_markup"]["inline_keyboard"]
        for button in row if button.get("callback_data", "").startswith("approve:")
    ]


async def wait(found, seconds: float = 25.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = found()
        if value:
            return value
        await asyncio.sleep(0.2)
    return None


class Org:
    pass


class World:
    def __init__(self) -> None:
        self.owner = ""
        self.updates = 0

    def rows(self, sql: str, *args: object) -> list[dict]:
        with psycopg.connect(self.owner) as connection:
            cursor = connection.execute(sql, args)
            names = [item.name for item in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()]

    def telegram(self, org: Org, **payload: object) -> tuple[dict, dict, bytes]:
        self.updates += 1
        headers = {"x-telegram-bot-api-secret-token": HOOK}
        return headers, {}, json.dumps({"update_id": self.updates, **payload}).encode()

    async def press(self, org: Org, data: str) -> None:
        person = {"id": org.chat, "is_bot": False, "first_name": "Reviewer"}
        await self.runtime.channels.receive_webhook(org.channel_key, *self.telegram(org, callback_query={
            "id": f"press-{self.updates}", "from": person, "data": data,
            "message": {"message_id": 2, "chat": {"id": org.chat, "type": "private"}, "date": 0},
        }))

    async def deliver(self, org: Org, *accounts, secret: str = APP_SECRET):
        headers, body = delivery(secret, *accounts)
        return await self.runtime.host.receive_webhook(org.key, "POST", {}, headers, body)


async def make_org(world: World, name: str, chat: int) -> Org:
    org = Org()
    org.chat = chat
    tenants, database = world.tenants, world.database
    tenant = await tenants.create_tenant(TenantRequest(
        name=name, name_ar="شركة وهمية", slug=name.lower(), kind=TenantKind.COMPANY,
        owner_email=f"owner@{name.lower()}.example.test",
    ))
    org.tenant = tenant.id
    started = world.started
    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant.id), written.append,
    )
    await world.migrator.execute(written[0])
    with psycopg.connect(world.owner) as connection:
        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module("igdm.network", profiles, started.modules, started.registries,
                   str(tenant.id), query, query=query)
    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org_store, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="e2e")
    person = await users.find_by_email(f"owner@{name.lower()}.example.test")
    first = await members.member_for_user(ctx, person.id)
    admin = Context(tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="e2e")
    workspace = await org_store.create_workspace(admin, "Main", name_ar="الرئيسي")
    org.ctx = ctx.in_workspace(workspace.id)
    person = await users.create_user(f"reviewer@{name.lower()}.example.test", "Reviewer", Locale.EN)
    member = await members.add_member(admin, person.id, email=person.email, display_name="Reviewer")
    reviewer = await roles.role_by_key(org.ctx, "reviewer")
    await roles.grant(admin, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
        role_id=reviewer.id, scope=Scope(ScopeKind.TENANT),
    ))
    org.member = member
    return org


async def connect_channel(world: World, org: Org) -> None:
    vault, runtime = world.vault, world.runtime
    bot = await vault.put(org.ctx, "chat-bot-token", SecretValue("made-up-bot-token"), purpose="channel")
    hook = await vault.put(org.ctx, "chat-webhook", SecretValue(HOOK), purpose="channel")
    connection = await runtime.connections.create_connection(org.ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    org.channel_key = connection.settings["webhook_key"]
    desk = await runtime.directory.desk_for(org.ctx)
    code = await desk.issue_code(org.ctx, org.member.id)
    person = {"id": org.chat, "is_bot": False, "first_name": "Reviewer"}
    await runtime.channels.receive_webhook(org.channel_key, *world.telegram(org, message={
        "message_id": 1, "date": 0, "chat": {"id": org.chat, "type": "private"}, "from": person,
        "text": f"/link {code}",
    }))


async def add_account(world: World, org: Org, external: str, key: str = "") -> ConnectedAccount:
    vault, runtime = world.vault, world.runtime
    app = await vault.put(org.ctx, f"ig-app-{external}", SecretValue(APP_SECRET), purpose="network")
    verify = await vault.put(org.ctx, f"ig-verify-{external}", SecretValue(VERIFY), purpose="network")
    token = await vault.put(org.ctx, f"ig-token-{external}", SecretValue("made-up-token"),
                            purpose="network")
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=org.ctx.workspace_id,
        network=NetworkId("igdm.network"), external_id=external, handle=f"shop_{external}",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
        reply_window=ReplyWindow.TIMED, webhook_secret_ref=app.id, webhook_challenge_ref=verify.id,
    )
    await runtime.store.save_account(org.ctx, account)
    await runtime.registry.network("igdm.network").save_token_ref(org.ctx, account.id, token.id)
    if key:
        await runtime.host.join_webhook(org.ctx, account.id, key)
    else:
        org.key = await runtime.host.open_webhook(org.ctx, account.id)
    return account


async def add_flow(world: World, org: Org, name: str, action: str, kind: str) -> None:
    await world.runtime.flow.create(org.ctx, Flow(
        id=FlowId(new_id()), name=name, status=FlowStatus.ACTIVE, trigger_id="flows.interaction",
        action_id=action, approval=FlowApproval.AUTOMATIC, network_id="igdm.network",
        interaction_kind=kind,
    ))


def sends(world: World) -> list[str]:
    found = []
    for request in world.sim.sent:
        url = request.url.split("graph.instagram.com")[-1]
        found.append(url + " " + (request.body or b"").decode())
    return found


def publications(world: World, org: Org) -> list[dict]:
    return world.rows("select * from conv_publications where tenant_id = %s order by created_at", org.tenant)


def short(rows: list[dict], *keys: str) -> list[dict]:
    return [{k: str(row.get(k))[:120] for k in keys if k in row} for row in rows]


def stored(world: World, mid: str) -> list[dict]:
    return short(
        world.rows("select * from conv_interactions where external_id = %s", mid),
        "external_id", "text", "unreadable", "source_erased_at", "reply_window_ends_at", "tenant_id")


def told(world: World, org: Org) -> list[str]:
    """The newest refused-run events of one organisation, as stored."""
    rows = world.rows(
        "select e::text as line from domain_events e where tenant_id = %s "
        "and e::text like '%%run_refused%%' order by e::text desc", org.tenant)
    return [f"{len(rows)} run_refused events"] + [row["line"][:400] for row in rows[:2]]


async def card_for(world: World, org: Org, account: str, item: dict, seconds: float = 25.0):
    """Deliver one item and return the new approve button, or None."""
    before = len(buttons(org.chat))
    reply = await world.deliver(org, (account, [item]))
    found = await wait(lambda: len(buttons(org.chat)) > before, seconds)
    if reply.status != 200:
        print("delivery status", reply.status, getattr(reply, "dropped", None))
    return buttons(org.chat)[-1] if found else None


async def approve(world: World, org: Org, data: str, seconds: float = 20.0) -> list[str]:
    """Press, then the requests that left for Instagram because of it."""
    before = len(world.sim.sent)
    await world.press(org, data)
    await wait(lambda: len(world.sim.sent) > before, seconds)
    await asyncio.sleep(2)
    return sends(world)[before:]


async def s_challenge(world: World, a: Org, b: Org) -> None:
    query = {"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "12345"}
    good = await world.runtime.host.receive_webhook(a.key, "GET", query, {}, b"")
    report("challenge answered", good.status == 200 and good.body in (b"12345", "12345"),
           (good.status, good.body))
    bad = await world.runtime.host.receive_webhook(
        a.key, "GET", {**query, "hub.verify_token": "wrong"}, {}, b"")
    report("challenge wrong token refused", bad.status == 401, bad.status)
    reply = await world.deliver(a, ("a1", [message("p0", "mid-bad", "hello")]), secret="not-it")
    report("bad signature refused", reply.status == 401, reply.status)


async def s_multi(world: World, a: Org, b: Org) -> None:
    accounts = (
        ("a1", [message("p1", "mid-a1", "Do you ship abroad?")]),
        ("a2", [message("p2", "mid-a2", "Are you open today?")]),
        ("b1", [message("p3", "mid-b1", "What does it cost?")]),
    )
    reply = await world.deliver(a, *accounts)
    await asyncio.sleep(3)
    found = {mid: stored(world, mid) for mid in ("mid-a1", "mid-a2", "mid-b1")}
    report("one delivery, two accounts of org A stored", bool(found["mid-a1"] and found["mid-a2"]),
           (reply.status, getattr(reply, "dropped", None)))
    report("org B's entry, same delivery, sent only to A's address, is stored", bool(found["mid-b1"]),
           "dropped as another organisation's" if not found["mid-b1"] else "")
    reply = await world.deliver(b, *accounts)
    await asyncio.sleep(3)
    rows = stored(world, "mid-b1")
    again = stored(world, "mid-a1")
    report("same delivery handed to B's address too stores B's entry once",
           len(rows) == 1 and rows[0]["tenant_id"] == str(b.tenant) and len(again) == 1,
           (reply.status, getattr(reply, "dropped", None)))


async def s_comment(world: World, a: Org, b: Org) -> None:
    before = len(world.sim.sent)
    item = comment("p10", "c-10", "Is this in stock?")
    data = await card_for(world, a, "a1", item)
    report("comment: card, nothing sent before approval", bool(data) and len(world.sim.sent) == before)
    if not data:
        report("comment: publications", False, short(publications(world, a), "state", "error", "detail"))
        return
    left = await approve(world, a, data)
    report("comment: approve sends exactly one public reply",
           len(left) == 1 and "/c-10/replies" in left[0], left)
    cards = len(buttons(a.chat))
    total = len(world.sim.sent)
    reply = await world.deliver(a, ("a1", [item]))
    await asyncio.sleep(5)
    report("repeated delivery: no new card, no new send",
           len(buttons(a.chat)) == cards and len(world.sim.sent) == total, reply.status)


async def s_dm_edit(world: World, a: Org, b: Org) -> None:
    old = await card_for(world, a, "a1", message("p11", "mid-11", "I want the red one."))
    report("direct message: card", bool(old))
    if not old:
        return
    cards = len(buttons(a.chat))
    await world.deliver(a, ("a1", [edit("p11", "mid-11", "Sorry, I want the blue one.")]))
    await wait(lambda: len(buttons(a.chat)) > cards, 25)
    new = buttons(a.chat)[-1] if len(buttons(a.chat)) > cards else None
    left = await approve(world, a, old, 8)
    report("edit: pressing the old card sends nothing", not left, left)
    report("edit: a new card arrives", bool(new), stored(world, "mid-11"))
    if new:
        left = await approve(world, a, new)
        report("edit: the new reply is sent once as a private message",
               len(left) == 1 and '"id": "p11"' in left[0], left)


async def s_deleted_message(world: World, a: Org, b: Org) -> None:
    data = await card_for(world, a, "a1", message("p12", "mid-12", "My number is made up."))
    gone = {"sender": {"id": "p12"}, "timestamp": int(time.time() * 1000),
            "message": {"mid": "mid-12", "is_deleted": True}}
    await world.deliver(a, ("a1", [gone]))
    await asyncio.sleep(2)
    left = await approve(world, a, data, 8) if data else []
    rows = stored(world, "mid-12")
    report("unsent message: words gone, waiting reply not sent",
           bool(data) and not left and bool(rows) and rows[0]["text"] == "", (rows, left))


async def s_unsupported(world: World, a: Org, b: Org) -> None:
    data = await card_for(world, a, "a1", message("p13", "mid-13", "", is_unsupported=True), 6)
    report("unsupported message: stored, no card", data is None and bool(stored(world, "mid-13")),
           stored(world, "mid-13"))


async def s_opt_out(world: World, a: Org, b: Org) -> None:
    waiting = await card_for(world, a, "a1", message("p14", "mid-14", "Tell me about delivery."))
    stop = await card_for(world, a, "a1", message("p14", "mid-15", "stop"), 6)
    left = await approve(world, a, waiting, 8) if waiting else []
    report("opt-out: no card for it, the waiting reply is not sent",
           bool(waiting) and stop is None and not left, left)
    later = await card_for(world, a, "a1", message("p14", "mid-16", "One more question"), 6)
    report("opt-out: a later message gets no card", later is None)
    arabic = await card_for(world, a, "a1", message("p15", "mid-17", "توقف عن مراسلتي"), 6)
    report("opt-out in Arabic: no card", arabic is None)


async def s_window(world: World, a: Org, b: Org) -> None:
    total = len(world.sim.sent)
    old = message("p16", "mid-18", "Sent long ago", at=time.time() - 25 * 3600)
    data = await card_for(world, a, "a1", old, 12)
    left = await approve(world, a, data, 8) if data else []
    report("outside 24 hours: nothing sent", len(world.sim.sent) == total,
           ("card shown" if data else "no card", left,
            told(world, a)))


async def s_private_reply(world: World, a: Org, b: Org) -> None:
    before = len(world.sim.sent)
    data = await card_for(world, b, "b1", comment("p20", "c-20", "Can you message me the price?"))
    report("private reply to a comment: card", bool(data) and len(world.sim.sent) == before)
    if not data:
        report("private reply: publications", False,
               short(publications(world, b), "state", "error", "detail"))
        return
    left = await approve(world, b, data)
    report("private reply: one send addressed by comment_id",
           len(left) == 1 and '"comment_id": "c-20"' in left[0],
           (left, short(publications(world, b)[-1:], "state", "error", "detail")))


async def s_silence(world: World, a: Org, b: Org) -> None:
    data = await card_for(world, a, "a1", message("p21", "mid-21", "Where is my order?"))
    world.sim.mode = "silence"
    total = len(world.sim.sent)
    if data:
        await approve(world, a, data)
        await asyncio.sleep(15)
    world.sim.mode = "ok"
    report("no answer to a send: one request only",
           bool(data) and len(world.sim.sent) == total + 1,
           short(publications(world, a)[-1:], "state", "error", "detail"))


async def s_gone(world: World, a: Org, b: Org) -> None:
    data = await card_for(world, a, "a1", comment("p22", "c-22", "Nice colour"))
    world.sim.mode = "gone"
    left = await approve(world, a, data) if data else []
    world.sim.mode = "ok"
    report("deleted comment or blocking person: platform refuses, one request", len(left) == 1,
           (short(publications(world, a)[-1:], "state", "error", "detail"), stored(world, "c-22")))


async def s_rate(world: World, a: Org, b: Org) -> None:
    data = await card_for(world, a, "a1", message("p23", "mid-23", "Do you have gift cards?"))
    world.sim.mode = "rate"
    left = await approve(world, a, data) if data else []
    await asyncio.sleep(6)
    world.sim.mode = "ok"
    report("rate limit: one request, the reply waits", len(left) == 1,
           short(publications(world, a)[-1:], "state", "error", "detail"))


async def s_expired(world: World, a: Org, b: Org) -> None:
    data = await card_for(world, b, "b1", comment("p24", "c-24", "Do you restock?"))
    world.sim.mode = "expired"
    left = await approve(world, b, data) if data else []
    account = None
    status = short(world.rows("select * from conv_accounts where external_id = 'b1'"), "status")
    report("expired token: account asks for a new sign-in",
           len(left) == 1 and status and status[0]["status"] == "needs_reauth", status)
    reply = await world.deliver(b, ("b1", [message("p25", "mid-25", "Still there?")]))
    await asyncio.sleep(3)
    report("needs_reauth: deliveries still stored", bool(stored(world, "mid-25")), reply.status)
    world.sim.mode = "ok"
    total = len(world.sim.sent)
    account = await world.runtime.store.get_account(b.ctx, b.account_id)
    await world.runtime.store.save_account(b.ctx, dataclasses.replace(
        account, status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc)))
    await wait(lambda: len(world.sim.sent) > total, 70)
    report("new sign-in: the approved reply is sent after it",
           any("c-24" in line for line in sends(world)[total:]), sends(world)[total:])


async def s_no_disclosure(world: World, a: Org, b: Org) -> None:
    before = len(told(world, a))
    Stand.disclose = False
    total = len(world.sim.sent)
    data = await card_for(world, a, "a1", message("p40", "mid-40", "Can you help me?"), 15)
    Stand.disclose = True
    report("a draft without the disclosure: what staff and the person get", len(world.sim.sent) == total,
           ("card shown" if data else "no card", told(world, a), before,
            short(world.rows("select * from conv_interactions where external_id = 'mid-40'"),
                  "external_id", "text", "answered_at")))


def deletion_body(secret: str, user: str) -> bytes:
    """A made-up data deletion callback, signed by KazSocial's own signer."""
    import base64

    payload = base64.urlsafe_b64encode(json.dumps(
        {"algorithm": "HMAC-SHA256", "issued_at": int(time.time()), "user_id": user}
    ).encode()).rstrip(b"=")
    headers = sign_request_headers(
        DELETION_SCHEME, secret, payload, message_id="made-up", timestamp=datetime.now(timezone.utc))
    signature = headers["x-signed-request-signature"]
    return urlencode({"signed_request": f"{signature}.{payload.decode()}"}).encode()


async def s_deletion_request(world: World, a: Org, b: Org) -> None:
    for org, account, user, mid, label in (
        (b, "b1", "p30", "mid-30", "one account on the address"),
        (a, "a1", "p31", "mid-31", "two accounts sharing the app secret"),
    ):
        await world.deliver(org, (account, [message(user, mid, "Please forget me later")]))
        await asyncio.sleep(3)
        reply = await world.runtime.host.receive_webhook(
            org.key, "POST", {}, {"content-type": "application/x-www-form-urlencoded"},
            deletion_body(APP_SECRET, user))
        await asyncio.sleep(3)
        people = short(world.rows(
            "select p.* from conv_people p join conv_interactions i on i.person_id = p.id "
            "where i.external_id = %s", mid), "external_user_id", "handle", "deleted_at")
        rows = stored(world, mid)
        erased = bool(rows) and rows[0].get("source_erased_at") not in (None, "None")
        report(f"data deletion callback, {label}: person erased", erased,
               (reply.status, getattr(reply, "dropped", None), reply.body, rows, people))


async def main(owner: str, key_file: Path) -> None:
    world = World()
    world.owner = owner
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"
    connections = Connections()
    connections.values["secret://owner"] = owner
    world.migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    world.started = started = await start(world.migrator, world.migrator)
    role = f"kazsocial_example_{secrets.token_hex(8)}"
    password = secrets.token_hex(16)
    await prepare_runtime_role(world.migrator, role, password)
    connections.values["secret://app"] = f"{owner} user={role} password={password}"
    world.database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})
    world.tenants = PostgresTenantStore({
        "database": PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections}),
    })
    a = await make_org(world, "Alpha", 4242)
    b = await make_org(world, "Beta", 4343)
    key_file.write_bytes(secrets.token_bytes(32))
    world.vault = BuiltinVault({"database": world.database, "master_key_path": str(key_file)})
    http = PinnedHttpClient()
    world.sim = InstagramSimulator()
    world.runtime = build_runtime(RuntimeNeeds(
        database=world.database, registries=started.registries, modules=started.modules,
        secrets=world.vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "igdm.network": {"http": world.sim}},
    ))
    for org in (a, b):
        await connect_channel(world, org)
    await add_account(world, a, "a1")
    await add_account(world, a, "a2", a.key)
    b.account_id = (await add_account(world, b, "b1")).id
    await add_flow(world, a, "Comments", "flows.answer", "igdm.comment")
    await add_flow(world, a, "Messages", "flows.send_private", "igdm.message")
    await add_flow(world, b, "Comments privately", "igdm.private_reply", "igdm.comment")
    await add_flow(world, b, "Messages", "flows.send_private", "igdm.message")
    print("set up", flush=True)
    await world.runtime.start()
    for scenario in (
        s_challenge, s_multi, s_comment, s_dm_edit, s_deleted_message, s_unsupported, s_opt_out,
        s_window, s_no_disclosure, s_private_reply, s_silence, s_gone, s_rate, s_deletion_request, s_expired,
    ):
        try:
            await asyncio.wait_for(scenario(world, a, b), 90)
        except Exception:  # noqa: BLE001 - report it and go on to the next
            traceback.print_exc()
            report(scenario.__name__, False, "raised, see above")
        world.sim.mode = "ok"
    await world.runtime.stop()
    server.shutdown()
    print("SUMMARY")
    print("\n".join(RESULTS))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(),
                         Path(folder) / "master.key"))
