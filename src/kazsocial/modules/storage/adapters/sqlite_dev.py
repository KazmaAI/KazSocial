"""SQLite, for development only: no row security, so never for real data."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.storage.ports import (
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


class SqliteDevDatabase(Adapter, DatabasePort, MigrationPort):
    """SQLite for development only. Stub: every method raises NotWired.

    aiosqlite with a schema translated from the Postgres migrations (no row security, no pgvector, no
    triggers). Refuses to start unless the install runs in development mode.
    """

    option_id = "storage.sqlite_dev"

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

    async def tenant_ids(self) -> list[TenantId]:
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
