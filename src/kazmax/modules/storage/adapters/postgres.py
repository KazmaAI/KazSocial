"""Postgres: the database of every area, its read replicas and its migrations."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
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


class PostgresMigrator(Adapter, MigrationPort):
    """Schema migrations for Postgres. Stub: every method raises NotWired.

    Applies kazmax/db/migrations in order, each file in one transaction, under pg_advisory_lock, and
    records version and SHA-256 in schema_migrations. Forward only.
    """

    option_id = "storage.migrations.postgres"

    async def applied(self) -> list[MigrationRecord]:
        self._not_wired()

    async def pending(self) -> list[MigrationRecord]:
        self._not_wired()

    async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[MigrationRecord]:
        self._not_wired()

    async def verify(self) -> list[str]:
        self._not_wired()

    async def lock_holder(self) -> str | None:
        self._not_wired()
