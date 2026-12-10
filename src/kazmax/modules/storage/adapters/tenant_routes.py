"""Routes from outside keys to organisations, in the global tenant_routes table."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.ids import TenantId
from kazmax.kernel.base import Adapter
from kazmax.modules.storage.ports import RouteKind, TenantRoute, TenantRoutesPort


class PostgresTenantRoutes(Adapter, TenantRoutesPort):
    """Tenant routes in Postgres. Stub: every method raises NotWired.

    tenant_routes rows (kind, key, tenant_id), unique on (kind, key); resolve is one indexed read with no
    row security, and add refuses a key that already routes to another tenant.
    """

    option_id = "storage.tenant_routes.postgres"

    async def resolve(self, kind: RouteKind, key: str) -> TenantId | None:
        self._not_wired()

    async def add(self, ctx: Context, kind: RouteKind, key: str) -> TenantRoute:
        self._not_wired()

    async def remove(self, ctx: Context, kind: RouteKind, key: str) -> bool:
        self._not_wired()

    async def list_routes(self, ctx: Context, *, kind: RouteKind | None = None) -> list[TenantRoute]:
        self._not_wired()

    async def remove_all(self, ctx: Context) -> int:
        self._not_wired()
