"""One outside module from its wheel, end to end.

Run by a Python that has the KazSocial wheel and the module's wheel installed, with
no repository on ``sys.path``. It starts a disposable pgvector Postgres, applies
every migration, applies the module's own profile to a new organisation, then
runs the composition example printed in ``docs/10-developer-guide.md`` and
delivers one reply through the module's simulator. No real platform is called.

``KAZSOCIAL_OUTSIDE_MODULE`` names the module (default ``bluesky.network``).
The exit code is 0 only when the simulator received the reply.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import selectors
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

CONTAINER = f"kazsocial-pg18-outside-{uuid4().hex[:10]}"
REF = "secret://00000000-0000-7000-8000-0000000000c1"
TENANT = "00000000-0000-7000-8000-0000000000c2"
WORKSPACE = "00000000-0000-7000-8000-0000000000c3"
#: No chat module is installed here. The connection names the shared reply
#: approval option (enabled below), and this script supplies the chat simulator.
CHANNEL = "conversations.approval.reply"
SECRET = "outside-hook-secret"
ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"```python runtime\n(.*?)```", re.DOTALL)


def say(text: str) -> None:
    print(text, flush=True)


def _cmd(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, capture_output=True, check=False, text=True, encoding="utf-8", errors="replace",
    )


def main() -> int:
    module = os.environ.get("KAZSOCIAL_OUTSIDE_MODULE", "bluesky.network")
    password = "kazsocial-outside-password"
    _cmd(["docker", "rm", "-f", CONTAINER])
    started = _cmd([
        "docker", "run", "-d", "--name", CONTAINER, "--rm", "-p", "127.0.0.1::5432",
        "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
    ])
    if started.returncode != 0:
        say("Postgres did not start: " + (started.stderr or started.stdout)[-500:])
        return 1
    try:
        mapped = _cmd(["docker", "port", CONTAINER, "5432"])
        binding = mapped.stdout.strip().splitlines()[0]
        if not binding.startswith("127.0.0.1:"):
            say("The database port is not bound to 127.0.0.1 only.")
            return 1
        port = binding.rsplit(":", 1)[1]
        admin = f"host=127.0.0.1 port={port} dbname=postgres user=postgres password={password}"
        return _run(lambda: _path(admin, module))
    finally:
        _cmd(["docker", "stop", CONTAINER])


def _run(work):
    if sys.platform == "win32":
        loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        return asyncio.run(work(), loop_factory=loop)
    return asyncio.run(work())


async def _path(admin: str, module_id: str) -> int:
    import psycopg

    from kazsocial import start
    from kazsocial.modules.profiles.services.profiles import (
        add_module, apply_profile, load_registered,
    )
    from kazsocial.modules.runtime.services.registry import AdapterRegistry, build_registry
    from kazsocial.modules.security.adapters.http import PinnedHttpClient
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator

    dsn = await _ready(psycopg, admin)
    say("Postgres is ready.")
    vault = _Vault({REF: dsn})
    migrator = PostgresMigrator({"dsn_ref": REF, "secrets": vault})
    started = await start(migrator, migrator)
    await migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{TENANT}', 'outsiderun', 'Outside', 'خارجي', 'company') on conflict (id) do nothing"
    )
    await migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{WORKSPACE}', '{TENANT}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    profiles = load_registered(started.modules)
    prefix = module_id.split(".", 1)[0]
    profile_id = next(
        name for name in profiles
        if name.startswith(prefix + ".") and name.endswith(".profile")
    )
    written: list[str] = []
    apply_profile(
        profiles[profile_id], profiles, started.modules, started.registries, TENANT,
        written.append,
    )
    for sql in written:
        await migrator.execute(sql)
    say(f"The profile {profile_id} is applied.")

    def query(sql: str) -> str:
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute("select set_config('kazsocial.tenant_id', %s, false)", (TENANT,))
            row = conn.execute(sql).fetchone()
        return "" if row is None or row[0] is None else str(row[0])

    written = []
    add_module(
        "conversations", profiles, started.modules, started.registries, TENANT,
        written.append, query=query, options_on=("conversations.approval.reply",),
    )
    for sql in written:
        await migrator.execute(sql)
    say("The shared reply option is on.")

    app = PostgresDatabase({"dsn_ref": REF, "secrets": vault})
    http = PinnedHttpClient()
    from kazsocial_bluesky_network.simulator import BlueskySimulator

    sim = BlueskySimulator()
    server = await sim.serve()
    port = server.sockets[0].getsockname()[1]
    # Built as the composition builds it, so the adapter has its settings reader.
    built = build_registry(
        started.modules, started.registries, {"database": app, "http": http, "secrets": vault},
        module_config={module_id: {
            "allow_private": True, "base_url": f"http://127.0.0.1:{port}",
        }},
    )
    network = built.network("bluesky.network")
    channel = _Channel(vault)
    registry = AdapterRegistry(
        {"bluesky.network": network}, {CHANNEL: channel},
        {"bluesky.network": (
            ("conversations.reply", "reply", "in_reply_to"),
            ("conversations.send_private", "send_private", "person"),
        )},
        {"bluesky.network": "polling"},
    )
    try:
        return await _deliver(
            migrator, app, vault, registry, started, sim, channel, module_id,
        )
    finally:
        server.close()
        await server.wait_closed()


async def _deliver(migrator, app, vault, registry, started, sim, channel, module_id) -> int:
    from datetime import datetime, timezone

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, Draft, DraftId, DraftState,
        DraftVersion, IntakeCursor, IntakeReceive, Interaction, InteractionId, NetworkId,
        Visibility,
    )
    from kazsocial.modules.governor.adapters.postgres import PostgresCircuitStore
    from kazsocial.modules.governor.ports import (
        Circuit, CircuitId, CircuitMode, TrustLevel, UseKind,
    )

    ctx = Context(
        tenant_id=TenantId(UUID(TENANT)), actor=Actor(ActorKind.SYSTEM, UUID(int=1)),
        trace_id="outside", workspace_id=WorkspaceId(UUID(WORKSPACE)),
    )
    hook = new_id()
    connection_id = ChannelConnectionId(new_id())
    await migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{TENANT}', 'outside-hook', 'channel')"
    )
    await migrator.execute(
        "insert into channel_connections "
        "(id, tenant_id, kind, name, signing_secret_ref_id, status) values "
        f"('{connection_id}', '{TENANT}', '{CHANNEL}', 'Outside', '{hook}', 'active')"
    )
    vault._values[f"secret://{hook}"] = SECRET

    user, member, role, permission, grant, link = (
        new_id(), new_id(), new_id(), new_id(), new_id(), new_id(),
    )
    await migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'staff-outside@madeup.test', 'staff-outside@madeup.test', 'Staff')"
    )
    await migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{TENANT}', '{user}', 'active', 'Staff')"
    )
    await migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{TENANT}', 'outside-reviewer', 'Reviewer', 'مراجع')"
    )
    await migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{permission}', '{TENANT}', '{role}', 'approval.decide')"
    )
    await migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{grant}', '{TENANT}', '{member}', '{role}', 'tenant')"
    )
    await migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link}', '{TENANT}', '{member}', '{connection_id}', "
        "'staff-outside', 'chat-outside', now())"
    )

    now = datetime.now(timezone.utc)
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(WORKSPACE)),
        network=NetworkId(module_id), external_id="acct-outside", handle="outside",
        status=AccountStatus.CONNECTED, connected_at=now,
    )
    cursor = IntakeCursor(
        id=new_id(), account_id=account.id, stream="mentions",
        receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
    )
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account.id, network=NetworkId(module_id),
        kind="bluesky.mention", external_id="post-outside", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, text="hello", language="en",
    )
    draft = Draft(
        id=DraftId(new_id()), account_id=account.id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
    )
    version = DraftVersion(
        id=new_id(), draft_id=draft.id, number=1, text="The outside wording.",
        language="en", written_at=now, by_agent=True,
    )

    from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore

    await PostgresConversationStore(
        {"database": app}, registries=started.registries,
    ).save_account(ctx, account)
    await PostgresCircuitStore({"database": app}).save_circuit(ctx, Circuit(
        id=CircuitId(new_id()), account_id=account.id, use=UseKind.MENTION,
        mode=CircuitMode.OPEN, trust=TrustLevel.ON_ITS_OWN,
    ))

    block = FENCE.search((ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8"))
    if block is None:
        say("The guide prints no runtime example.")
        return 1
    namespace: dict = {}
    exec(block.group(1), namespace)  # noqa: S102 - the guide's own code

    import kazsocial.composition as composition

    original = composition.build_runtime
    holder: dict = {}

    def keep(*args, **kwargs):
        holder["runtime"] = original(*args, **kwargs)
        return holder["runtime"]

    async def press(draft_id) -> None:
        card = await migrator.fetch_text(
            "select id::text from channel_approval_cards "
            f"where draft_id = '{draft_id}' and member_id = '{member}'"
        )
        if not card:
            raise AssertionError("no card was stored for the reviewer")
        channel.payload = f"approve:{card}"
        desk = holder["runtime"].desk_for(connection_id)
        if desk is None:
            raise AssertionError("the runtime has no desk for the connection")
        await desk.receive(ctx, {}, b"{}")

    composition.build_runtime = keep
    code = 0
    try:
        await namespace["demo"](
            database=app, registries=started.registries, modules=started.modules,
            secrets=vault, models=object(), registry=registry,
            ctx=ctx, account=account, cursor=cursor, interaction=interaction,
            draft=draft, version=version, press=press,
        )
    except Exception:  # the script's one report
        import traceback

        traceback.print_exc()
        say("The outside run failed.")
        code = 1
    finally:
        composition.build_runtime = original
        if holder.get("runtime") is not None:
            await holder["runtime"].stop()
    if code:
        return code
    if not sim.posts:
        say("The simulator received no reply.")
        return 1
    say(f"The simulator received the reply: {sim.posts[0]!r}")
    say("The outside run is done.")
    return 0


class _Channel:
    """The staff chat app the runtime sends cards to and takes a press from."""

    def __init__(self, vault) -> None:
        self.config = {"secrets": vault}
        self.payload = ""
        self.cards: list[tuple[str, str]] = []

    async def verify_webhook(self, headers, body, secret):
        del headers, body
        return bool(secret) and secret == SECRET

    async def parse_webhook(self, headers, body):
        from datetime import datetime, timezone

        from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind

        del headers, body
        return (IncomingMessage(
            kind=MessageKind.BUTTON_PRESS, chat_id="chat-outside",
            chat_type=ChatType.DIRECT, sender_id="staff-outside",
            external_id="press-outside", received_at=datetime.now(timezone.utc),
            button_payload=self.payload,
        ),)

    async def send_card(self, ctx, connection, chat_id, card):
        from kazsocial.modules.channels.ports import SentMessage

        del ctx, connection
        self.cards.append((str(chat_id), card.body))
        return SentMessage(external_id=f"card-{len(self.cards)}", chat_id=chat_id)


async def _ready(psycopg, admin: str) -> str:
    for _ in range(60):
        try:
            conn = await psycopg.AsyncConnection.connect(admin, connect_timeout=2, autocommit=True)
        except Exception:
            await asyncio.sleep(1)
            continue
        try:
            current = str((await (await conn.execute("select current_database()")).fetchone())[0])
            if "test" not in current.lower():
                exists = await conn.execute(
                    "select 1 from pg_database where datname = %s", ("kazsocial_test",),
                )
                if await exists.fetchone() is None:
                    await conn.execute("create database kazsocial_test")
                admin = admin.replace("dbname=postgres", "dbname=kazsocial_test")
                continue
            return admin
        finally:
            await conn.close()
    raise RuntimeError("the database did not become ready")


class _Vault:
    """The connection string and one channel secret. It is not printed."""

    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    async def reveal_connection(self, ref: str) -> str:
        return self._values[ref]

    async def reveal(self, ref: str) -> str:
        return self._values[ref]

    async def resolve(self, ctx, ref) -> object:
        from kazsocial.modules.security.ports import SecretValue

        del ctx
        key = ref.uri() if hasattr(ref, "uri") else str(ref)
        return SecretValue(self._values[key])


if __name__ == "__main__":
    raise SystemExit(main())
