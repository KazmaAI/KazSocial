"""The Postgres connection pool: bounded, one per loop, and never carrying a tenant.

The tests run against a real Postgres (a pgvector container, or
``KAZSOCIAL_TEST_DATABASE``). A connection is reset and checked before each use
and before it is pooled again; a connection that had an error, a cancellation
or a failed reset is closed, never reused.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_TENANT = "00000000-0000-7000-8000-0000000000a1"
_OTHER = "00000000-0000-7000-8000-0000000000a2"
_REF = "secret://00000000-0000-7000-8000-0000000000a3"
_PASSWORD = "pool-password-not-in-config"
_LOCK = 918273
_CONTAINER = f"kazsocial-pg18-pool-{uuid4().hex[:10]}"


def _listen() -> SimpleNamespace:
    named = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    if named:
        return SimpleNamespace(admin=named, container=None, owned=False)
    password = "kazsocial-test-password"
    # A name of its own for each start: Docker may still be removing the last one.
    name = f"{_CONTAINER}-{uuid4().hex[:6]}"
    proc = subprocess.run(
        [
            "docker", "run", "-d", "--name", name, "--rm", "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or proc.stdout)[-500:])
    mapped = subprocess.run(
        ["docker", "port", name, "5432"], capture_output=True, text=True, check=False,
    )
    binding = mapped.stdout.strip().splitlines()[0]
    if not binding.startswith("127.0.0.1:"):
        raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
    port = binding.rsplit(":", 1)[1]
    admin = _conninfo("127.0.0.1", port, "postgres", "postgres", password)
    return SimpleNamespace(admin=admin, container=name, owned=True)


_SETUP = """
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'kazsocial_app') then
        create role kazsocial_app login password '{password}' nosuperuser nobypassrls;
    else
        alter role kazsocial_app password '{password}' nosuperuser nobypassrls;
    end if;
end
$$;
create table if not exists pool_rows (
    id bigserial primary key,
    tenant_id uuid not null,
    note text not null
);
alter table pool_rows enable row level security;
alter table pool_rows force row level security;
drop policy if exists pool_rows_tenant on pool_rows;
create policy pool_rows_tenant on pool_rows
    using (tenant_id = nullif(current_setting('kazsocial.tenant_id', true), '')::uuid)
    with check (tenant_id = nullif(current_setting('kazsocial.tenant_id', true), '')::uuid);
grant select, insert, update, delete on pool_rows to kazsocial_app;
grant usage, select on sequence pool_rows_id_seq to kazsocial_app;
truncate pool_rows;
"""


async def _prepare(admin: str) -> None:
    import psycopg

    conn = await psycopg.AsyncConnection.connect(admin, autocommit=True, connect_timeout=10)
    try:
        await conn.execute(_SETUP.format(password=_PASSWORD))
    finally:
        await conn.close()


@pytest.fixture(scope="module")
def ready():
    target = _listen()
    admin = run(_wait_and_create(target.admin))
    run(_prepare(admin))
    vault = MemoryVault({_REF: _as_role(admin, "kazsocial_app", _PASSWORD)})

    def make(**pool: object) -> PostgresDatabase:
        return PostgresDatabase({"dsn_ref": _REF, "secrets": vault, "pool": pool})

    try:
        yield SimpleNamespace(make=make, admin=admin, vault=vault)
    finally:
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def _ctx(tenant: str = _TENANT) -> Context:
    return Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="pool"
    )


def _app_sessions(admin: str) -> int:
    async def count() -> int:
        import psycopg

        conn = await psycopg.AsyncConnection.connect(admin, autocommit=True, connect_timeout=10)
        try:
            cur = await conn.execute(
                "select count(*) from pg_stat_activity where usename = 'kazsocial_app'"
            )
            row = await cur.fetchone()
            return int(row[0])
        finally:
            await conn.close()

    for _ in range(20):
        if run(count()) == 0:
            return 0
        time.sleep(0.25)
    return run(count())


def test_a_pooled_connection_never_carries_a_tenant_or_session_state(ready) -> None:
    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1)
        try:
            async def first(session):
                await session.execute(
                    "insert into pool_rows (tenant_id, note) values (%s, %s)",
                    (UUID(_TENANT), "first"),
                )
                await session.execute("set session application_name = 'first-tenant'")
                await session.execute("set session kazsocial_probe.value = 'left'")
                await session.execute("select pg_advisory_lock(%s)", (_LOCK,))
                await session.execute("create temporary table pool_temp (x int)")
                return (
                    [row["note"] for row in await session.fetch_all("select note from pool_rows")],
                    await session.fetch_value("select pg_backend_pid()"),
                )

            notes, first_pid = await app.transaction(_ctx(_TENANT), first)
            assert notes == ["first"]

            async def second(session):
                return {
                    "rows": await session.fetch_all("select note from pool_rows"),
                    "tenant": await session.fetch_value(
                        "select coalesce(current_setting('kazsocial.tenant_id', true), '')"
                    ),
                    "name": await session.fetch_value("select current_setting('application_name')"),
                    "probe": await session.fetch_value(
                        "select coalesce(current_setting('kazsocial_probe.value', true), '')"
                    ),
                    "temp": await session.fetch_value(
                        "select to_regclass('pg_temp.pool_temp') is not null"
                    ),
                    "lock": await session.fetch_value(
                        "select pg_try_advisory_lock(%s)", (_LOCK,)
                    ),
                    "pid": await session.fetch_value("select pg_backend_pid()"),
                }

            seen = await app.transaction(_ctx(_OTHER), second)
            assert seen["pid"] == first_pid
            if seen["lock"]:
                await app.transaction(
                    _ctx(_OTHER), lambda s: s.execute("select pg_advisory_unlock(%s)", (_LOCK,))
                )
            assert seen["rows"] == []
            assert seen["tenant"] == _OTHER
            assert seen["name"] == ""
            assert seen["probe"] == ""
            assert seen["temp"] is False
            assert seen["lock"] is True

            async def unbound(session):
                return await session.fetch_value(
                    "select coalesce(current_setting('kazsocial.tenant_id', true), '')"
                )

            assert await app.dispatcher_transaction(unbound) == ""
        finally:
            await app.close()

    run(scenario())


def test_a_connection_after_an_error_is_closed_not_reused(ready) -> None:
    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1)
        try:
            async def failing(session):
                await session.execute("set session application_name = 'broken'")
                await session.execute(
                    "insert into pool_rows (tenant_id, note) values (%s, %s)",
                    (UUID(_TENANT), "failing"),
                )
                raise RuntimeError("boom")

            with pytest.raises(RuntimeError):
                await app.transaction(_ctx(_TENANT), failing)
            stats = await app.pool_stats()
            assert stats.idle == 0

            async def second(session):
                return (
                    await session.fetch_all("select note from pool_rows"),
                    await session.fetch_value("select current_setting('application_name')"),
                )

            rows, name = await app.transaction(_ctx(_OTHER), second)
            assert rows == []
            assert name == ""
        finally:
            await app.close()

    run(scenario())


def test_a_cancelled_caller_closes_its_connection(ready) -> None:
    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1)
        try:
            started = asyncio.Event()

            async def stuck(session):
                await session.execute("set session application_name = 'cancelled'")
                await session.execute(
                    "insert into pool_rows (tenant_id, note) values (%s, %s)",
                    (UUID(_TENANT), "cancelled"),
                )
                started.set()
                await asyncio.Event().wait()

            task = asyncio.create_task(app.transaction(_ctx(_TENANT), stuck))
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            stats = await app.pool_stats()
            assert stats.idle == 0

            async def second(session):
                return (
                    await session.fetch_all("select note from pool_rows"),
                    await session.fetch_value("select current_setting('application_name')"),
                )

            rows, name = await app.transaction(_ctx(_OTHER), second)
            assert rows == []
            assert name == ""
        finally:
            await app.close()

    run(scenario())


def test_a_small_pool_caps_two_hundred_concurrent_transactions(ready) -> None:
    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=4, acquire_timeout_s=30)
        in_use: list[int] = []
        try:
            async def one(index: int) -> int:
                async def work(session):
                    in_use.append((await app.pool_stats()).in_use)
                    await asyncio.sleep(0.005)
                    return int(await session.fetch_value("select pg_backend_pid()"))

                return await app.transaction(_ctx(_TENANT), work)

            pids = await asyncio.gather(*(one(index) for index in range(200)))
            stats = await app.pool_stats()
            assert len(set(pids)) <= 4
            assert max(in_use) <= 4
            assert stats.size <= 4
            assert stats.in_use == 0
        finally:
            await app.close()

    run(scenario())


def test_a_server_side_kill_is_survived_by_the_next_transaction(ready) -> None:
    async def scenario() -> None:
        import psycopg

        app = ready.make(min_size=0, max_size=1)
        try:
            async def work(session):
                return int(await session.fetch_value("select pg_backend_pid()"))

            first = await app.transaction(_ctx(_TENANT), work)
            admin = await psycopg.AsyncConnection.connect(ready.admin, autocommit=True)
            try:
                await admin.execute(
                    "select pg_terminate_backend(pid) from pg_stat_activity "
                    "where usename = 'kazsocial_app' and pid <> pg_backend_pid()"
                )
            finally:
                await admin.close()
            second = await app.transaction(_ctx(_TENANT), work)
            assert second != first
            assert (await app.pool_stats()).in_use == 0
        finally:
            await app.close()

    run(scenario())


def test_one_thousand_transactions_open_one_connection(ready, monkeypatch) -> None:
    import kazsocial.modules.storage.adapters.postgres as postgres

    calls: list[int] = []
    original = postgres._open

    async def counted(config):
        calls.append(1)
        return await original(config)

    monkeypatch.setattr(postgres, "_open", counted)

    async def scenario() -> None:
        app = ready.make(min_size=1, max_size=10)
        pids: set[int] = set()
        try:
            async def work(session):
                pids.add(int(await session.fetch_value("select pg_backend_pid()")))

            for _ in range(1000):
                await app.transaction(_ctx(_TENANT), work)
            stats = await app.pool_stats()
            assert len(calls) == 1
            assert len(pids) == 1
            assert stats.size == 1
            assert stats.idle == 1
        finally:
            await app.close()

    run(scenario())


def test_the_wait_ends_in_a_clear_error_and_never_names_the_dsn(ready) -> None:
    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1, acquire_timeout_s=1)
        held = asyncio.Event()
        release = asyncio.Event()
        try:
            async def holder(session):
                held.set()
                await release.wait()

            task = asyncio.create_task(app.transaction(_ctx(_TENANT), holder))
            await held.wait()
            started = time.monotonic()
            with pytest.raises(ConfigError) as info:
                await app.transaction(_ctx(_OTHER), holder)
            elapsed = time.monotonic() - started
            assert elapsed < 10
            assert "pool" in str(info.value).lower()
            assert _PASSWORD not in str(info.value)
            release.set()
            await task
        finally:
            release.set()
            await app.close()

    run(scenario())


def test_a_nested_transaction_runs_in_a_savepoint(ready) -> None:
    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1)
        try:
            async def outer(session):
                pid = await session.fetch_value("select pg_backend_pid()")

                async def inner(inner_session):
                    assert await inner_session.fetch_value("select pg_backend_pid()") == pid
                    await inner_session.execute(
                        "insert into pool_rows (tenant_id, note) values (%s, %s)",
                        (UUID(_TENANT), "inner"),
                    )
                    return "inner"

                assert await app.transaction(_ctx(_TENANT), inner) == "inner"

                async def failing(inner_session):
                    await inner_session.execute(
                        "insert into pool_rows (tenant_id, note) values (%s, %s)",
                        (UUID(_TENANT), "rolled back"),
                    )
                    raise ValueError("inner")

                with pytest.raises(ValueError):
                    await app.transaction(_ctx(_TENANT), failing)
                notes = [
                    row["note"] for row in await session.fetch_all("select note from pool_rows")
                ]
                with pytest.raises(ConfigError):
                    await app.transaction(_ctx(_OTHER), inner)
                with pytest.raises(ConfigError):
                    await app.transaction(_ctx(_TENANT), inner, read_only=True)
                return notes

            notes = await app.transaction(_ctx(_TENANT), outer)
            assert "inner" in notes
            assert "rolled back" not in notes
        finally:
            await app.close()

    run(scenario())


def test_the_pool_belongs_to_its_loop(ready) -> None:
    app = ready.make(min_size=0, max_size=2)

    async def session() -> int:
        async def work(db_session):
            return int(await db_session.fetch_value("select pg_backend_pid()"))

        first = await app.transaction(_ctx(_TENANT), work)
        second = await app.transaction(_ctx(_TENANT), work)
        assert first == second
        return first

    first = run(session())
    run(app.close())
    assert _app_sessions(ready.admin) == 0

    second = run(session())
    run(app.close())
    assert _app_sessions(ready.admin) == 0
    assert first != second


def test_the_end_of_a_loop_leaves_nothing_open(ready) -> None:
    app = ready.make(min_size=1, max_size=2)

    async def session() -> None:
        async def work(db_session):
            return await db_session.fetch_value("select 1")

        await app.transaction(_ctx(_TENANT), work)

    run(session())
    assert _app_sessions(ready.admin) == 0


def test_a_pool_setting_outside_its_bounds_is_refused(ready) -> None:
    async def scenario() -> None:
        for pool in ({"max_size": 0}, {"max_size": 101}, {"min_size": 5, "max_size": 2}):
            app = ready.make(**pool)
            with pytest.raises(ConfigError):
                await app.transaction(_ctx(_TENANT), lambda s: s.fetch_value("select 1"))

    run(scenario())


def test_a_failed_connection_never_shows_its_secret() -> None:
    secret = "very-secret-password"
    vault = MemoryVault(
        {_REF: f"host=127.0.0.1 port=1 dbname=nowhere user=nobody password={secret}"}
    )
    app = PostgresDatabase({"dsn_ref": _REF, "secrets": vault})

    async def scenario() -> None:
        async def work(session):
            return await session.fetch_value("select 1")

        with pytest.raises(ConfigError) as info:
            await app.transaction(_ctx(_TENANT), work)
        assert secret not in str(info.value)
        stats = await app.pool_stats()
        assert secret not in repr(stats)

    run(scenario())


_PROBE_ROLE = "kazsocial_probe"
_PROBE_PASSWORD = "probe-password-not-in-config"


async def _ensure_probe_role(admin: str) -> None:
    import psycopg
    from psycopg import sql

    conn = await psycopg.AsyncConnection.connect(admin, autocommit=True, connect_timeout=10)
    try:
        exists = await conn.execute("select 1 from pg_roles where rolname = %s", (_PROBE_ROLE,))
        verb = "alter" if await exists.fetchone() is not None else "create"
        await conn.execute(
            sql.SQL(f"{verb} role {{}} login password {{}} nobypassrls").format(
                sql.Identifier(_PROBE_ROLE), sql.Literal(_PROBE_PASSWORD)
            )
        )
    finally:
        await conn.close()


def test_a_transaction_on_another_database_takes_its_own_connection(ready) -> None:
    """P1: the held connection belongs to one adapter; another takes its own, with its role."""
    other_ref = "secret://00000000-0000-7000-8000-0000000000a4"

    async def scenario() -> None:
        await _ensure_probe_role(ready.admin)
        vault = MemoryVault({other_ref: _as_role(ready.admin, _PROBE_ROLE, _PROBE_PASSWORD)})
        other = PostgresDatabase(
            {"dsn_ref": other_ref, "secrets": vault, "pool": {"min_size": 0, "max_size": 1}}
        )
        app = ready.make(min_size=0, max_size=1)
        try:
            async def outer(session):
                mine = (
                    await session.fetch_value("select current_user"),
                    await session.fetch_value("select pg_backend_pid()"),
                )

                async def inner(inner_session):
                    return (
                        await inner_session.fetch_value("select current_user"),
                        await inner_session.fetch_value("select pg_backend_pid()"),
                    )

                return mine, await other.transaction(_ctx(_OTHER), inner)

            (outer_role, outer_pid), (inner_role, inner_pid) = await app.transaction(
                _ctx(_TENANT), outer
            )
            assert outer_role == "kazsocial_app"
            assert inner_role == _PROBE_ROLE
            assert inner_pid != outer_pid
        finally:
            await other.close()
            await app.close()

    run(scenario())


def test_every_due_idle_connection_is_closed(ready) -> None:
    """P2: the coldest connection at the bottom of the LIFO list expires too."""
    from kazsocial.modules.storage.adapters.postgres import _LoopPool
    from kazsocial.modules.storage.ports import PoolSettings

    async def scenario() -> None:
        settings = PoolSettings(
            min_size=0, max_size=4, acquire_timeout_s=10,
            idle_timeout_s=0.05, max_lifetime_s=3600,
        )
        pool = _LoopPool(
            asyncio.get_running_loop(), settings, {"dsn_ref": _REF, "secrets": ready.vault}
        )
        try:
            cold = await pool.acquire()
            warm = await pool.acquire()
            await pool.release(cold)
            await asyncio.sleep(0.1)
            await pool.release(warm)
            assert pool.stats().idle == 1
            bottom = await pool.acquire()
            top = await pool.acquire()
            await pool.release(bottom)
            await pool.release(top)
            assert pool.stats().idle == 2
            pool._idle[0].idle_since -= 100
            fresh = await pool.acquire()
            assert pool.stats().idle == 0
            await pool.release(fresh)
        finally:
            await pool.close()

    run(scenario())


class _FailingClose:
    """A connection whose close fails, as a server-side close can."""

    def __init__(self, conn: object) -> None:
        self._conn = conn

    def __getattr__(self, name: str) -> object:
        return getattr(self._conn, name)

    async def close(self) -> None:
        raise RuntimeError("close failed")


class _SlowClose:
    """A connection whose close waits until the test lets it finish."""

    def __init__(self, conn: object, reached: asyncio.Event, finish: asyncio.Event) -> None:
        self._conn = conn
        self._reached = reached
        self._finish = finish

    def __getattr__(self, name: str) -> object:
        return getattr(self._conn, name)

    async def close(self) -> None:
        self._reached.set()
        await self._finish.wait()
        await self._conn.close()


def _pool_for_waiter(ready):
    from kazsocial.modules.storage.adapters.postgres import _LoopPool
    from kazsocial.modules.storage.ports import PoolSettings

    settings = PoolSettings(
        min_size=0, max_size=1, acquire_timeout_s=10,
        idle_timeout_s=0, max_lifetime_s=3600,
    )
    return _LoopPool(
        asyncio.get_running_loop(), settings, {"dsn_ref": _REF, "secrets": ready.vault}
    )


def test_a_failed_close_does_not_reach_release_and_wakes_the_waiter(ready) -> None:
    """P?: a close that fails while releasing is not the caller's error.

    The failure: release awaited _expire before _wake, so the close's error
    reached the caller whose work had already succeeded.
    """

    async def scenario() -> None:
        pool = _pool_for_waiter(ready)
        waiter = None
        try:
            item = await pool.acquire()
            item.conn = _FailingClose(item.conn)
            waiter = asyncio.create_task(pool.acquire())
            while not pool.stats().waiting:
                await asyncio.sleep(0)
            await pool.release(item)
            taken = await asyncio.wait_for(waiter, 10)
            await pool.release(taken)
        finally:
            if waiter is not None:
                await asyncio.gather(waiter, return_exceptions=True)
            await pool.close()

    run(scenario())


def test_a_slow_close_does_not_delay_the_waiter(ready) -> None:
    """P?: release wakes a waiter before it expires the connection.

    The failure: release awaited _expire before _wake, so the waiter slept
    for as long as the close took although a connection was free.
    """

    async def scenario() -> None:
        pool = _pool_for_waiter(ready)
        reached = asyncio.Event()
        finish = asyncio.Event()
        releasing = None
        try:
            item = await pool.acquire()
            item.conn = _SlowClose(item.conn, reached, finish)
            waiter = asyncio.create_task(pool.acquire())
            while not pool.stats().waiting:
                await asyncio.sleep(0)
            releasing = asyncio.create_task(pool.release(item))
            await asyncio.wait_for(reached.wait(), 10)
            taken = await asyncio.wait_for(waiter, 10)
            assert not releasing.done()
            finish.set()
            await releasing
            await pool.release(taken)
        finally:
            finish.set()
            if releasing is not None:
                await asyncio.gather(releasing, return_exceptions=True)
            await pool.close()

    run(scenario())


def test_a_connection_that_fails_to_configure_is_closed(ready, monkeypatch) -> None:
    """P3: a connection opened and then not configured is closed, not left as a session."""
    import kazsocial.modules.storage.adapters.postgres as postgres

    opened: list[object] = []
    original = postgres._open

    class _Unconfigured:
        def __init__(self, conn: object) -> None:
            self._conn = conn

        def __getattr__(self, name: str) -> object:
            return getattr(self._conn, name)

        async def set_autocommit(self, value: bool) -> None:
            del value
            raise RuntimeError("cannot configure")

    async def counted(config):
        conn = await original(config)
        opened.append(conn)
        return _Unconfigured(conn)

    monkeypatch.setattr(postgres, "_open", counted)

    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1)
        try:
            with pytest.raises(RuntimeError):
                await app.transaction(_ctx(_TENANT), lambda s: s.fetch_value("select 1"))
        finally:
            await app.close()

    run(scenario())
    assert opened and opened[0].closed
    assert _app_sessions(ready.admin) == 0


def test_a_role_change_does_not_reach_the_next_transaction(ready) -> None:
    """P4: SET ROLE and SET SESSION AUTHORIZATION are gone after DISCARD ALL."""
    admin_ref = "secret://00000000-0000-7000-8000-0000000000a5"

    async def scenario() -> None:
        await _ensure_probe_role(ready.admin)
        app = PostgresDatabase({
            "dsn_ref": admin_ref, "secrets": MemoryVault({admin_ref: ready.admin}),
            "pool": {"min_size": 0, "max_size": 1},
        })
        try:
            async def changed(session):
                await session.execute(f"set role {_PROBE_ROLE}")
                await session.execute(f"set session authorization {_PROBE_ROLE}")
                return (
                    await session.fetch_value("select current_user"),
                    await session.fetch_value("select session_user"),
                    await session.fetch_value("select pg_backend_pid()"),
                )

            async def afterwards(session):
                return (
                    await session.fetch_value("select current_user"),
                    await session.fetch_value("select session_user"),
                    await session.fetch_value("select pg_backend_pid()"),
                )

            role, session_role, pid = await app.transaction(_ctx(_TENANT), changed)
            assert (role, session_role) == (_PROBE_ROLE, _PROBE_ROLE)
            user, session_user, next_pid = await app.transaction(_ctx(_TENANT), afterwards)
            assert next_pid == pid
            assert user == "postgres"
            assert session_user == "postgres"
        finally:
            await app.close()

    run(scenario())


def test_a_journal_write_inside_an_open_transaction_is_refused(ready) -> None:
    """P5: the record of a send must be durable before the send, not a savepoint."""
    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
    from kazsocial.modules.effects.ports import EffectIntent

    async def scenario() -> None:
        app = ready.make(min_size=0, max_size=1)
        journal = PostgresEffectJournal({"database": app})
        intent = EffectIntent(
            kind="channel.card", target=str(uuid4()), idempotency_key="card:one",
            request_digest="digest",
        )
        effect = uuid4()
        try:
            async def nested(session):
                assert app.in_transaction() is True
                with pytest.raises(ConfigError):
                    await journal.begin(_ctx(_TENANT), intent)
                with pytest.raises(ConfigError):
                    await journal.finish(
                        _ctx(_TENANT), effect, EffectResult(Outcome.DONE, effect)
                    )
                with pytest.raises(ConfigError):
                    await journal.refuse(_ctx(_TENANT), effect, detail="no")
                with pytest.raises(ConfigError):
                    await journal.reclaim(_ctx(_TENANT), effect, reason="no")
                assert await journal.in_transaction() is True

            await app.transaction(_ctx(_TENANT), nested)
            assert app.in_transaction() is False
            assert await journal.in_transaction() is False
        finally:
            await app.close()

    run(scenario())

