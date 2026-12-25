"""Run the Personal path on disposable Postgres and the simulators.

Print each step in English and Arabic. The container is removed at the end.
No live X, Telegram or model host.
"""

from __future__ import annotations

import asyncio
import selectors
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


_CONTAINER = f"kazsocial-pg18-demo-{uuid4().hex[:10]}"
_REF = "secret://00000000-0000-7000-8000-0000000000a1"
_TENANT = "00000000-0000-7000-8000-0000000000a2"
_WORKSPACE = "00000000-0000-7000-8000-0000000000a3"


def _utf8_stdio() -> None:
    """Write UTF-8 even when the console encoding cannot hold Arabic."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")


def _run_cmd(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a command and decode its output as UTF-8."""
    return subprocess.run(
        args, capture_output=True, check=False,
        text=True, encoding="utf-8", errors="replace",
    )


def say(en: str, ar: str) -> None:
    """One step, in both languages."""
    print(f"{en} / {ar}", flush=True)


def main() -> int:
    """Start Postgres, run the path, and always remove the container."""
    _utf8_stdio()
    owned = False
    try:
        password = "kazsocial-demo-password"
        _run_cmd(["docker", "rm", "-f", _CONTAINER])
        proc = _run_cmd(
            [
                "docker", "run", "-d", "--name", _CONTAINER, "--rm", "-p", "127.0.0.1::5432",
                "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
            ],
        )
        if proc.returncode != 0:
            say("Postgres did not start.", "لم تبدأ قاعدة البيانات.")
            return 1
        owned = True
        mapped = _run_cmd(["docker", "port", _CONTAINER, "5432"])
        binding = mapped.stdout.strip().splitlines()[0]
        if not binding.startswith("127.0.0.1:"):
            say("The database port is not local.", "منفذ قاعدة البيانات ليس محليا.")
            return 1
        port = binding.rsplit(":", 1)[1]
        admin = f"host=127.0.0.1 port={port} dbname=postgres user=postgres password={password}"
        return _run(lambda: _demo(admin))
    finally:
        if owned:
            _run_cmd(["docker", "stop", _CONTAINER])


def _run(build):
    if sys.platform == "win32":
        loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        return asyncio.run(build(), loop_factory=loop)
    return asyncio.run(build())


async def _demo(admin: str) -> int:
    import psycopg

    from kazsocial import start
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import PolicyRefused
    from kazsocial.kernel.ids import TenantId, new_id
    from kazsocial.modules.agent.services.drafting import DraftingService
    from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
    from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
    from kazsocial.modules.effects.services.service import EffectService
    from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
    from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
    from kazsocial.modules.flows.services.loop import FlowService
    from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
    from kazsocial.modules.governor.adapters.postgres import PostgresCircuitStore, PostgresDecisionLog
    from kazsocial.modules.governor.services.decide import Governor
    from kazsocial.modules.models.adapters.ollama import OllamaProvider
    from kazsocial.modules.security.adapters.http import PinnedHttpClient
    from kazsocial.modules.networks.x.adapters.network import XNetwork
    from kazsocial.modules.networks.x.adapters.simulator import FakeX
    from kazsocial.modules.networks.x.ports import XAccountId
    from kazsocial.modules.networks.x.services.mentions import XMentionService
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator

    dsn = await _ready(psycopg, admin)
    say("Postgres is ready.", "قاعدة البيانات جاهزة.")
    vault = _Vault({_REF: dsn})
    migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
    started = await start(migrator, migrator)
    await migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'democo', 'Demo', 'عرض', 'individual') on conflict (id) do nothing"
    )
    await migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    sqls: list[str] = []
    profiles = load_registered(started.modules)
    apply_profile(
        profiles["profiles.personal"], profiles, started.modules, started.registries, _TENANT, sqls.append,
    )
    await migrator.execute(sqls[0])
    say("Personal is applied.", "طُبّق الملف الشخصي.")
    ctx = Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="demo", workspace_id=UUID(_WORKSPACE),
        permissions=frozenset({"behaviour.manage"}),
    )
    app = PostgresDatabase({"dsn_ref": _REF, "secrets": vault})
    seen: list[bytes] = []

    async def handle(reader, writer):
        seen.append(await reader.read(65536))
        body = b'{"message":{"role":"assistant","content":"A fixed local answer."},"done":true}'
        head = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)
        writer.write(head + body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        config = {"database": app}
        store = PostgresConversationStore(config, registries=started.registries)
        journal = PostgresEffectJournal(config)
        flows = PostgresFlowStore(config)
        rules = _Rules()
        network = XNetwork({
            "database": app, "store": store, "api": FakeX(), "journal": journal, "flows": flows,
        })
        api = network.config["api"]
        governor = Governor(
            PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
            rules, None, store, network, rules, started.registries, app,
        )
        drafting = _Checked(DraftingService(None, OllamaProvider({
            "base_url": f"http://127.0.0.1:{port}", "model": "local", "http": PinnedHttpClient(),
        })))
        flow = FlowService(
            flows, store, started.registries, governor,
            EffectService(journal, PostgresKillSwitch(config), None), network, drafting,
            modules=started.modules,
        )
        mentions = XMentionService(api, None, None, None, None, None, None, store)
        await api.sim_seed_account(ctx, "madeup")
        connect = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
        account = await network.finish_connect(ctx, connect.state, "sim")
        say("The account is connected.", "تم ربط الحساب.")
        await flow.create(ctx, Flow(
            id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
            network_id="x.network",
        ))
        post = await api.sim_inject_mention(ctx, XAccountId(account.id), "alice", "please answer @madeup")
        await mentions.poll(ctx, XAccountId(account.id))
        say("One mention was stored.", "حُفظت إشارة واحدة.")
        item = await app.transaction(ctx, lambda session: session.fetch_value(
            "select id::text from conv_interactions where external_id = %s", (str(post.id),),
        ))
        await flow.run(ctx, UUID(str(item)))
        if b"<<<OUTSIDE" not in seen[0]:
            say("The draft was not fenced.", "لم تُسَيَّج المسودة.")
            return 1
        say("The draft was fenced.", "سُيّجت المسودة.")
        published = await app.transaction(ctx, lambda session: session.fetch_value(
            "select count(*) from conv_publications where state = 'published'",
        ))
        if int(published) != 1:
            say("The reply was not published.", "لم يُنشر الرد.")
            return 1
        say("The governor allowed the reply.", "سمح الضابط بالرد.")
        say("The reply was published.", "نُشر الرد.")
        try:
            await flow.run(ctx, UUID(str(item)))
        except PolicyRefused:
            say("A second reply was refused.", "رُفض رد ثان.")
        else:
            say("A second reply was not refused.", "لم يُرفض الرد الثاني.")
            return 1
    finally:
        server.close()
        await server.wait_closed()
    say("The demo is done.", "انتهى العرض.")
    return 0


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
    """The demo's connection string. It is not printed."""

    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    async def reveal_connection(self, ref: str) -> str:
        return self._values[ref]

    async def reveal(self, ref: str) -> str:
        return self._values[ref]


class _Checked:
    """The demo's fixed answer counts as checked. A real draft is not: the plain
    drafting path checks nothing, so its drafts wait for a person."""

    def __init__(self, inner) -> None:
        self._inner = inner

    async def draft_reply(self, ctx, request):
        found = await self._inner.draft_reply(ctx, request)
        return replace(found, needs_human=False, escalation_reason=None)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _Rules:
    """Empty answers, so a missing rule is not treated as permission."""

    async def bot_signals(self, ctx, account_id, external_user_id, interaction_id=None):
        from kazsocial.modules.moderation.ports import BotSignals

        del ctx, account_id, external_user_id, interaction_id
        return BotSignals()

    async def subject_policies(self, ctx):
        del ctx
        return ()

    async def posting_caps(self, ctx, account_id):
        del ctx, account_id
        return None

    async def blocklists(self, ctx):
        del ctx
        return ()

    async def engagement_rules(self, ctx, account_id):
        del ctx, account_id

    async def escalations(self, ctx, state):
        del ctx, state
        return ()

    async def results(self, ctx, subject_ref):
        del ctx, subject_ref
        return ()

    async def record_result(self, ctx, record):
        del ctx, record

    async def quiet_hours(self, ctx):
        del ctx
        return ()

    async def blackout_periods(self, ctx, since):
        del ctx, since
        return ()

    async def crisis_mode(self, ctx, workspace_id):
        from kazsocial.modules.governor.ports import CrisisLevel, CrisisMode

        del ctx
        return CrisisMode(workspace_id, CrisisLevel.NONE)

    async def policies(self, ctx, stage):
        del ctx, stage
        return ()

    async def match_blocklists(self, ctx, folded_text, external_user_id, domains):
        del ctx, folded_text, external_user_id, domains
        return ()


if __name__ == "__main__":
    raise SystemExit(main())
