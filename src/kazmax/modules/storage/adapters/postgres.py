"""Postgres: the database of every area, its read replicas and its migrations."""

from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.kernel.errors import ConfigError
from kazmax.modules.storage.ports import (
    T,
    DatabasePort,
    Isolation,
    MigrationPort,
    MigrationRecord,
    Params,
    PoolStats,
    ReplicaStatus,
    Session,
)


class PostgresDatabase(Adapter, DatabasePort):
    """PostgreSQL with row-level security. Stub: every method raises NotWired.

    PostgreSQL 16 or later through psycopg 3 (async) with its connection pool. Every transaction runs
    TENANT_BIND_SQL first; the application role owns no table and has no BYPASSRLS.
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


#: Session advisory lock for one apply. A small key: classid 0, objid this value.
_MIGRATION_LOCK = 874201


def psql_argv(config: Mapping[str, object]) -> list[str]:
    """The ``psql`` command in *config*, quiet and stopped on the first error.

    The disposable test database is reached by ``docker exec`` because that
    container publishes no host port. A later deploy can pass a ``psql`` that
    connects by a DSN. The command reads SQL on stdin.
    """
    raw = config.get("psql")
    if not isinstance(raw, (list, tuple)) or not raw or not all(isinstance(part, str) for part in raw):
        raise ConfigError("Postgres migrator needs a psql command in its config.")
    command = list(raw)
    if "ON_ERROR_STOP=1" not in command:
        command.extend(["-v", "ON_ERROR_STOP=1"])
    for flag in ("-q", "-t", "-A"):
        if flag not in command:
            command.append(flag)
    return command


def _sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def run_sql(command: Sequence[str], sql: str) -> str:
    """Run *sql* on one ``psql`` session. Raise ``ConfigError`` when ``psql`` fails.

    The call runs in a worker thread so the event loop does not block.
    """

    def once() -> str:
        env = dict(os.environ)
        env["PGCLIENTENCODING"] = "UTF8"
        proc = subprocess.run(
            list(command), input=sql.encode("utf-8"), capture_output=True, env=env,
        )
        err = proc.stderr.decode("utf-8", "replace")
        out = proc.stdout.decode("utf-8", "replace")
        if proc.returncode != 0:
            detail = (err or out).strip()
            raise ConfigError(detail[-500:] or "the database refused the statement")
        return out

    return await asyncio.to_thread(once)


class PostgresMigrator(Adapter, MigrationPort):
    """Schema migrations for Postgres.

    Applies the migration files in order, each file in one transaction, under
    one session advisory lock, and records the version and SHA-256 in
    ``schema_migrations``. Forward only. A file that changed after it was
    applied is refused, and nothing further is applied.
    """

    option_id = "storage.migrations.postgres"

    def _command(self) -> list[str]:
        return psql_argv(self.config)

    async def _text(self, sql: str) -> str:
        return await run_sql(self._command(), sql)

    async def execute(self, sql: str) -> None:
        """Run one statement. Used to install the rules after the migrations."""
        await self._text(sql)

    async def fetch_text(self, sql: str) -> str:
        """The last non-empty line ``psql`` printed for *sql*."""
        lines = [line.strip() for line in (await self._text(sql)).splitlines() if line.strip()]
        return lines[-1] if lines else ""

    async def applied(self) -> list[MigrationRecord]:
        present = await self.fetch_text("select to_regclass('public.schema_migrations') is not null")
        if present != "t":
            return []
        text = await self._text(
            "select source, version, name, checksum from schema_migrations order by source, version"
        )
        found: list[MigrationRecord] = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            source, version, name, checksum = line.split("|")
            found.append(MigrationRecord(version, name, checksum, source=source))
        return found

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
        if dry_run:
            return [item.record() for item in chosen]
        if not chosen:
            return []
        parts = [f"select pg_advisory_lock({_MIGRATION_LOCK});"]
        for item in chosen:
            body = item.path.read_text(encoding="utf-8")
            parts.append("begin;")
            parts.append(body)
            parts.append(
                "insert into schema_migrations (id, source, version, name, checksum, applied_by) "
                "values (gen_random_uuid(), "
                f"{_sql_text(item.source)}, {_sql_text(item.version)}, {_sql_text(item.name)}, "
                f"{_sql_text(item.checksum)}, 'kazmax');"
            )
            parts.append("commit;")
        parts.append(f"select pg_advisory_unlock({_MIGRATION_LOCK});")
        await self._text("\n".join(parts))
        return [item.record() for item in chosen]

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
