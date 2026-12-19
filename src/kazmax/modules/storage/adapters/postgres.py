"""Postgres: the database of every area, its read replicas and its migrations.

The connection string is a vault reference (``secret://``). The adapter asks
the vault in ``config["secrets"]`` and passes the value only to the driver.
It never reads the process environment, never puts the secret on a command
line, and never starts a child process.
"""

from __future__ import annotations

import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from typing import Protocol

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.kernel.errors import ConfigError
from kazmax.modules.storage.ports import (
    T,
    TENANT_BIND_SQL,
    DatabasePort,
    Isolation,
    MigrationPort,
    MigrationRecord,
    Params,
    PoolStats,
    ReplicaStatus,
    Session,
)

#: Session advisory lock for one apply. A small key: classid 0, objid this value.
_MIGRATION_LOCK = 874201
_REFUSED = (
    "The database connection is a vault reference. "
    "اتصال قاعدة البيانات مرجع في الخزنة."
)
_FAILED = "The database connection failed. تعذر الاتصال بقاعدة البيانات. "


class ConnectionVault(Protocol):
    """Resolves the one vault reference that holds the database connection."""

    async def reveal_connection(self, ref: str) -> str:
        """The connection string for *ref*. The caller must not log or store it."""


def sql_statements(sql: str) -> list[str]:
    """Split a migration script on semicolons that are not inside quotes or comments."""
    out: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        if sql.startswith("--", i):
            end = sql.find("\n", i)
            buf.append(sql[i:] if end < 0 else sql[i:end + 1])
            i = n if end < 0 else end + 1
            continue
        if sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            stop = n if end < 0 else end + 2
            buf.append(sql[i:stop])
            i = stop
            continue
        if sql[i] == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'":
                    if j + 1 < n and sql[j + 1] == "'":
                        j += 2
                        continue
                    j += 1
                    break
                j += 1
            buf.append(sql[i:j])
            i = j
            continue
        tag = _dollar_tag(sql, i)
        if tag is not None:
            closer = "$" + tag + "$"
            end = sql.find(closer, i + len(closer))
            stop = n if end < 0 else end + len(closer)
            buf.append(sql[i:stop])
            i = stop
            continue
        if sql[i] == ";":
            text = "".join(buf).strip()
            buf = []
            i += 1
            if _has_sql(text):
                out.append(text)
            continue
        buf.append(sql[i])
        i += 1
    text = "".join(buf).strip()
    if _has_sql(text):
        out.append(text)
    return out


def _dollar_tag(sql: str, i: int) -> str | None:
    """The tag of a dollar quote starting at *i*, or None when *i* is not one."""
    if i >= len(sql) or sql[i] != "$":
        return None
    j = i + 1
    while j < len(sql) and (sql[j].isalnum() or sql[j] == "_"):
        j += 1
    if j < len(sql) and sql[j] == "$":
        return sql[i + 1:j]
    return None


def _has_sql(text: str) -> bool:
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("--", i):
            end = text.find("\n", i)
            i = n if end < 0 else end + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if not text[i].isspace():
            return True
        i += 1
    return False


def _quiet(text: str, dsn: str) -> str:
    """*text* with the connection's password removed, so an error cannot carry it."""
    for part in dsn.split():
        if part.startswith("password="):
            secret = part[len("password="):]
            if secret:
                text = text.replace(secret, "****")
    return text


async def _reveal(config: Mapping[str, object]) -> str:
    """The connection string behind ``config["dsn_ref"]``. Never a literal in the config."""
    ref = config.get("dsn_ref")
    if not isinstance(ref, str) or not ref.startswith("secret://"):
        raise ConfigError(_REFUSED)
    secrets = config.get("secrets")
    method = getattr(secrets, "reveal_connection", None)
    if method is None:
        raise ConfigError(_REFUSED)
    value = method(ref)
    if hasattr(value, "__await__"):
        value = await value
    if hasattr(value, "reveal") and not isinstance(value, str):
        value = value.reveal()
    if not isinstance(value, str) or not value or value.startswith("secret://"):
        raise ConfigError(
            "The vault did not hold a database connection. الخزنة لا تحمل اتصال قاعدة البيانات."
        )
    return value


async def _open(config: Mapping[str, object]):
    """One connection. The secret reaches the driver in memory and nowhere else."""
    import psycopg
    from psycopg.rows import dict_row

    dsn = await _reveal(config)
    try:
        return await psycopg.AsyncConnection.connect(dsn, row_factory=dict_row, connect_timeout=10)
    except Exception as exc:
        raise ConfigError(_FAILED + _quiet(str(exc), dsn)[:300]) from None


def _adapt(sql: str, params: Params) -> tuple[str, Params]:
    """psycopg placeholders. A ``$1`` style statement becomes ``%s`` in appearance order."""
    if not params:
        return sql, params
    if isinstance(params, Mapping) or "$" not in sql:
        return sql, params
    return _NUMBERED.sub("%s", sql), tuple(params)


_NUMBERED = re.compile(r"\$\d+")


class _PgSession:
    """One transaction's statements. The tenant is already bound."""

    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def execute(self, sql: str, params: Params = ()) -> int:
        cur = await self._conn.execute(*_adapt(sql, params))  # type: ignore[attr-defined]
        return cur.rowcount

    async def execute_many(self, sql: str, rows: Sequence[Params]) -> int:
        query, _ = _adapt(sql, rows[0] if rows else ())
        adapted = [_adapt(sql, row)[1] for row in rows]
        async with self._conn.cursor() as cur:  # type: ignore[attr-defined]
            await cur.executemany(query, adapted)
            return cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else len(rows)

    async def fetch_all(self, sql: str, params: Params = ()) -> list[dict[str, object]]:
        cur = await self._conn.execute(*_adapt(sql, params))  # type: ignore[attr-defined]
        return list(await cur.fetchall())

    async def fetch_one(self, sql: str, params: Params = ()) -> dict[str, object] | None:
        cur = await self._conn.execute(*_adapt(sql, params))  # type: ignore[attr-defined]
        return await cur.fetchone()

    async def fetch_value(self, sql: str, params: Params = ()) -> object:
        row = await self.fetch_one(sql, params)
        if not row:
            return None
        return next(iter(row.values()))


class PostgresDatabase(Adapter, DatabasePort):
    """PostgreSQL with row-level security, through psycopg's async connection.

    Every transaction sets ``kazmax.tenant_id`` before the caller's statements.
    The connection's role is the one in the vault: it must not be a superuser
    and it must not bypass row security. Each call opens a connection and
    closes it. A pool waits until a call profile asks for one.
    """

    option_id = "storage.postgres"

    async def transaction(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        read_only: bool = False,
        isolation: Isolation = Isolation.READ_COMMITTED,
        timeout_s: float | None = None,
    ) -> T:
        conn = await _open(self.config)
        mode = "read only" if read_only else "read write"
        try:
            async with conn.transaction():
                await conn.execute(f"set transaction isolation level {isolation.value} {mode}")
                await conn.execute(TENANT_BIND_SQL.replace("$1", "%s"), (str(ctx.tenant_id),))
                if timeout_s is not None:
                    await conn.execute(
                        "select set_config('statement_timeout', %s, true)",
                        (str(int(timeout_s * 1000)),),
                    )
                return await work(_PgSession(conn))
        finally:
            await conn.close()

    async def read(
        self, ctx: Context, work: Callable[[Session], Awaitable[T]], *, max_lag_s: float | None = None
    ) -> T:
        return await self.transaction(ctx, work, read_only=True)

    async def copy_out(
        self, ctx: Context, table: str, columns: Sequence[str], *, where: str = "", params: Params = ()
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def copy_in(
        self, ctx: Context, table: str, columns: Sequence[str], rows: AsyncIterator[bytes]
    ) -> int:
        self._not_wired()

    async def notify(self, ctx: Context, channel: str, payload: str) -> None:
        self._not_wired()

    async def listen(self, channel: str) -> AsyncIterator[str]:
        self._not_wired()

    async def dispatcher_transaction(self, work: Callable[[Session], Awaitable[T]]) -> T:
        conn = await _open(self.config)
        try:
            async with conn.transaction():
                return await work(_PgSession(conn))
        finally:
            await conn.close()

    async def ping(self) -> float:
        conn = await _open(self.config)
        started = time.perf_counter()
        try:
            await conn.set_autocommit(True)
            await conn.execute("select 1")
            return (time.perf_counter() - started) * 1000
        finally:
            await conn.close()

    async def pool_stats(self) -> PoolStats:
        self._not_wired()

    async def replicas(self) -> list[ReplicaStatus]:
        self._not_wired()

    async def server_version(self) -> str:
        self._not_wired()

    async def extensions(self) -> list[str]:
        self._not_wired()

    async def close(self) -> None:
        """Nothing is kept open between calls."""
        return None


class PostgresReadReplicas(Adapter, DatabasePort):
    """Postgres read replicas. Stub: every method raises NotWired.

    Routes read-only work to streaming replicas whose lag (pg_last_xact_replay_timestamp) is within the
    caller's bound; writes and fresh reads go to the primary.
    """

    option_id = "storage.postgres.read_replicas"

    async def transaction(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        read_only: bool = False,
        isolation: Isolation = Isolation.READ_COMMITTED,
        timeout_s: float | None = None,
    ) -> T:
        self._not_wired()

    async def read(
        self, ctx: Context, work: Callable[[Session], Awaitable[T]], *, max_lag_s: float | None = None
    ) -> T:
        self._not_wired()

    async def copy_out(
        self, ctx: Context, table: str, columns: Sequence[str], *, where: str = "", params: Params = ()
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def copy_in(
        self, ctx: Context, table: str, columns: Sequence[str], rows: AsyncIterator[bytes]
    ) -> int:
        self._not_wired()

    async def notify(self, ctx: Context, channel: str, payload: str) -> None:
        self._not_wired()

    async def listen(self, channel: str) -> AsyncIterator[str]:
        self._not_wired()

    async def dispatcher_transaction(self, work: Callable[[Session], Awaitable[T]]) -> T:
        self._not_wired()

    async def ping(self) -> float:
        self._not_wired()

    async def pool_stats(self) -> PoolStats:
        self._not_wired()

    async def replicas(self) -> list[ReplicaStatus]:
        self._not_wired()

    async def server_version(self) -> str:
        self._not_wired()

    async def extensions(self) -> list[str]:
        self._not_wired()

    async def close(self) -> None:
        self._not_wired()


class PostgresMigrator(Adapter, MigrationPort):
    """Schema migrations for Postgres through psycopg.

    One connection holds the advisory lock for the whole run. Each file is one
    transaction. A failing file is rolled back and is not recorded. The lock
    is released and the run refuses to continue.
    """

    option_id = "storage.migrations.postgres"

    async def _rows(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        conn = await _open(self.config)
        try:
            await conn.set_autocommit(True)
            cur = await conn.execute(sql, params)
            if cur.description is None:
                return []
            return list(await cur.fetchall())
        finally:
            await conn.close()

    async def execute(self, sql: str) -> None:
        """Run each statement of *sql* and commit it. Used to install the rules."""
        conn = await _open(self.config)
        try:
            await conn.set_autocommit(True)
            for statement in sql_statements(sql):
                await conn.execute(statement)
        finally:
            await conn.close()

    async def fetch_text(self, sql: str) -> str:
        """The first value of *sql*, as text. A boolean is ``t`` or ``f``."""
        rows = await self._rows(sql)
        if not rows:
            return ""
        value = next(iter(rows[0].values()))
        if value is True:
            return "t"
        if value is False:
            return "f"
        if value is None:
            return ""
        return str(value)

    async def applied(self) -> list[MigrationRecord]:
        present = await self.fetch_text("select to_regclass('public.schema_migrations') is not null")
        if present != "t":
            return []
        rows = await self._rows(
            "select source, version, name, checksum from schema_migrations order by source, version"
        )
        return [
            MigrationRecord(
                str(row["version"]), str(row["name"]), str(row["checksum"]), source=str(row["source"]),
            )
            for row in rows
        ]

    async def _pending_files(self):
        from kazmax.kernel import loader
        from kazmax.modules.storage.services.migrations import discover

        files = discover(modules=loader.find_modules())
        done = {(rec.source, rec.version) for rec in await self.applied()}
        return files, [item for item in files if (item.source, item.version) not in done]

    async def pending(self) -> list[MigrationRecord]:
        _files, pending = await self._pending_files()
        return [item.record() for item in pending]

    async def verify(self) -> list[str]:
        from kazmax.kernel import loader
        from kazmax.modules.storage.services.migrations import checksum_problems, discover

        files = discover(modules=loader.find_modules())
        return checksum_problems(files, await self.applied())

    async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[MigrationRecord]:
        from kazmax.modules.storage.services.migrations import checksum_problems

        files, pending = await self._pending_files()
        problems = checksum_problems(files, await self.applied())
        if problems:
            raise ConfigError(
                "A migration changed after it was applied, so KazmaX will not migrate. "
                "تغير ترحيل بعد تطبيقه، ولن يرحّل KazmaX. " + "; ".join(problems)
            )
        chosen = _up_to(files, pending, target)
        if dry_run or not chosen:
            return [item.record() for item in chosen]
        conn = await _open(self.config)
        applied: list[MigrationRecord] = []
        try:
            await conn.set_autocommit(True)
            await conn.execute("select pg_advisory_lock(%s)", (_MIGRATION_LOCK,))
            try:
                for item in chosen:
                    await self._apply_one(conn, item)
                    applied.append(item.record())
            finally:
                await conn.execute("select pg_advisory_unlock(%s)", (_MIGRATION_LOCK,))
        finally:
            await conn.close()
        return applied

    async def _apply_one(self, conn: object, item: object) -> None:
        body = item.path.read_text(encoding="utf-8")  # type: ignore[attr-defined]
        await conn.set_autocommit(False)  # type: ignore[attr-defined]
        try:
            for statement in sql_statements(body):
                await conn.execute(statement)  # type: ignore[attr-defined]
            await conn.execute(  # type: ignore[attr-defined]
                "insert into schema_migrations (id, source, version, name, checksum, applied_by) "
                "values (gen_random_uuid(), %s, %s, %s, %s, 'kazmax')",
                (item.source, item.version, item.name, item.checksum),  # type: ignore[attr-defined]
            )
            await conn.commit()  # type: ignore[attr-defined]
        except Exception as exc:
            await conn.rollback()  # type: ignore[attr-defined]
            label = item.label  # type: ignore[attr-defined]
            raise ConfigError(
                f"Migration {label} failed, so KazmaX will not migrate. "
                f"فشل الترحيل {label}، ولن يرحّل KazmaX. " + str(exc)[:300]
            ) from None
        finally:
            await conn.set_autocommit(True)  # type: ignore[attr-defined]

    async def lock_holder(self) -> str | None:
        text = await self.fetch_text(
            "select coalesce((select a.usename || ':' || a.pid::text "
            "from pg_locks l join pg_stat_activity a on a.pid = l.pid "
            f"where l.locktype = 'advisory' and l.classid = 0 and l.objid = {_MIGRATION_LOCK} "
            "and l.granted limit 1), '')"
        )
        return text or None


def _up_to(files: list, pending: list, target: str | None) -> list:
    """Pending files up to and including *target* (a migration label).

    A target that is already applied selects nothing: later files stay pending.
    """
    if target is None:
        return list(pending)
    labels = [item.label for item in files]
    if target not in labels:
        raise ConfigError(f"There is no migration '{target}'. لا ترحيل باسم '{target}'.")
    allowed = set(labels[: labels.index(target) + 1])
    return [item for item in pending if item.label in allowed]
