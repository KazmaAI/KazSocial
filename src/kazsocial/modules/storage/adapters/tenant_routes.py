"""Routes from outside keys to organisations, in the tenant_routes table."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import RouteKind, TenantRoute, TenantRoutesPort


class PostgresTenantRoutes(Adapter, TenantRoutesPort):
    """Tenant routes in Postgres, in the tenant_routes table.

    Rows are (kind, key, tenant_id), unique on (kind, key) across every
    organisation. The table has forced row security, so a bound organisation
    reads and writes only its own rows.

    ``resolve`` runs before any organisation is known, so it uses the port's
    tenantless transaction (``dispatcher_transaction``) and asks
    ``kazsocial_route_tenant``, which answers one key with one id and lists
    nothing. Every other method runs in the caller's tenant-bound transaction.
    ``add`` refuses a key that already routes to another organisation: the key
    stays unique, and its row is not readable.
    """

    option_id = "storage.tenant_routes.postgres"

    def _db(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The tenant routes have no database. توجيه الجهات بلا قاعدة.")
        return database

    async def resolve(self, kind: RouteKind, key: str) -> TenantId | None:
        """The organisation a key routes to, or None. An inactive one routes nothing."""

        async def work(session):
            found = await session.fetch_value(
                "select kazsocial_route_tenant(%s, %s)",
                (str(kind), key),
            )
            return None if found is None else TenantId(found)

        return await self._db().dispatcher_transaction(work)

    async def resolve_state(self, kind: RouteKind, key: str) -> tuple[TenantId, bool] | None:
        async def work(session):
            row = await session.fetch_one(
                "select o_tenant, o_active from kazsocial_route_state(%s, %s)", (str(kind), key),
            )
            if row is None or row["o_tenant"] is None:
                return None
            return TenantId(row["o_tenant"]), bool(row["o_active"])

        return await self._db().dispatcher_transaction(work)

    async def add(self, ctx: Context, kind: RouteKind, key: str) -> TenantRoute:
        async def work(session):
            await session.execute(
                "insert into tenant_routes (id, kind, key, tenant_id) "
                "values (%s, %s, %s, %s) on conflict (kind, key) do nothing",
                (new_id(), str(kind), key, ctx.tenant_id),
            )
            row = await session.fetch_one(
                "select tenant_id from tenant_routes where kind = %s and key = %s",
                (str(kind), key),
            )
            # Row security hides another organisation's row, so none means taken.
            if row is None or str(row["tenant_id"]) != str(ctx.tenant_id):
                raise PolicyRefused(
                    "That key already routes to another organisation. "
                    "هذا المفتاح موجّه إلى جهة أخرى.",
                    policy_id="storage.tenant_routes",
                )
            return TenantRoute(kind=kind, key=key, tenant_id=ctx.tenant_id)

        return await self._db().transaction(ctx, work)

    async def remove(self, ctx: Context, kind: RouteKind, key: str) -> bool:
        async def work(session):
            removed = await session.execute(
                "delete from tenant_routes where kind = %s and key = %s and tenant_id = %s",
                (str(kind), key, ctx.tenant_id),
            )
            return bool(removed)

        return await self._db().transaction(ctx, work)

    async def list_routes(self, ctx: Context, *, kind: RouteKind | None = None) -> list[TenantRoute]:
        wanted = None if kind is None else str(kind)

        async def work(session):
            rows = await session.fetch_all(
                "select kind, key, tenant_id from tenant_routes where tenant_id = %s "
                "and (cast(%s as text) is null or kind = cast(%s as text)) order by kind, key",
                (ctx.tenant_id, wanted, wanted),
            )
            return [
                TenantRoute(
                    kind=RouteKind(row["kind"]), key=str(row["key"]),
                    tenant_id=TenantId(row["tenant_id"]),
                )
                for row in rows
            ]

        return await self._db().transaction(ctx, work)

    async def remove_all(self, ctx: Context) -> int:
        async def work(session):
            return await session.execute(
                "delete from tenant_routes where tenant_id = %s", (ctx.tenant_id,),
            )

        return await self._db().transaction(ctx, work)
