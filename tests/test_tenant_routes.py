"""The routes of one organisation are closed to another. Real Postgres.

The runtime connects as the role ``prepare_runtime_role`` makes. A route is
read before any organisation is bound, so one function that runs as the owner
answers that one question and nothing else.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial import start
from kazsocial.composition import prepare_runtime_role
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazsocial.modules.storage.ports import RouteKind
from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresTenantStore
from kazsocial.modules.tenancy.ports import TenantKind, TenantRequest, TenantStatus
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_owner_without_superuser import _APP, _OWNER, boss  # noqa: F401
from test_setup_calls import _organisation, _stores, _system
from test_start import MemoryVault, _as_role, run

_KIND = RouteKind.CHANNEL_WEBHOOK
_UNBOUND = "kazsocial.tenant_id|invalid input syntax for type uuid"
_ROLE_REF = "secret://00000000-0000-7000-8000-0000000000f3"
_UNFORCED = (
    "select coalesce(string_agg(c.relname, ',' order by c.relname), '') from pg_class c "
    "join pg_namespace n on n.oid = c.relnamespace "
    "where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm', 'f') "
    "and exists (select 1 from pg_attribute a where a.attrelid = c.oid "
    "and a.attname = 'tenant_id' and not a.attisdropped) "
    "and not (c.relrowsecurity and c.relforcerowsecurity "
    "and exists (select 1 from pg_policy p where p.polrelid = c.oid))"
)


@pytest.fixture(scope="module")
def runtime(ready):
    """The database as the role prepare_runtime_role makes, not a hand-made one."""
    run(prepare_runtime_role(ready.migrator, "kazsocial_routes", "made-up-routes"))
    owner = ready.migrator.config["secrets"]._values[ready.migrator.config["dsn_ref"]]
    vault = MemoryVault({_ROLE_REF: _as_role(owner, "kazsocial_routes", "made-up-routes")})
    return PostgresDatabase({"dsn_ref": _ROLE_REF, "secrets": vault})


async def _two(ready, runtime):
    """Two organisations, one route each, and the routes over the runtime's role."""
    s = _stores(ready)
    one, one_ctx, _ = await _organisation(s)
    two, two_ctx, _ = await _organisation(s)
    routes = PostgresTenantRoutes({"database": runtime})
    mine, theirs = uuid4().hex, uuid4().hex
    await routes.add(one_ctx, _KIND, mine)
    await routes.add(two_ctx, _KIND, theirs)
    return SimpleNamespace(
        stores=s, routes=routes, one=one, two=two, one_ctx=one_ctx, two_ctx=two_ctx,
        mine=mine, theirs=theirs,
    )


def _sql(database, ctx, statement, params=(), *, fetch=False):
    async def work(session):
        if fetch:
            return await session.fetch_all(statement, params)
        return await session.execute(statement, params)

    if ctx is None:
        return database.dispatcher_transaction(work)
    return database.transaction(ctx, work)


def test_an_organisation_does_not_reach_anothers_route(ready, runtime) -> None:
    async def scenario() -> None:
        w = await _two(ready, runtime)
        seen = await _sql(runtime, w.one_ctx, "select key from tenant_routes", fetch=True)
        assert [row["key"] for row in seen] == [w.mine]
        assert await _sql(
            runtime, w.one_ctx, "update tenant_routes set key = key || 'x' where key = %s",
            (w.theirs,)) == 0
        assert await _sql(
            runtime, w.one_ctx, "delete from tenant_routes where key = %s", (w.theirs,)) == 0
        with pytest.raises(Exception, match="row-level security"):
            await _sql(
                runtime, w.one_ctx,
                "insert into tenant_routes (id, kind, key, tenant_id) values (%s, %s, %s, %s)",
                (uuid4(), str(_KIND), uuid4().hex, w.two.id))
        with pytest.raises(Exception, match="row-level security"):
            await _sql(
                runtime, w.one_ctx, "update tenant_routes set tenant_id = %s where key = %s",
                (w.two.id, w.mine))
        assert await w.routes.remove(w.one_ctx, _KIND, w.theirs) is False

        with pytest.raises(PolicyRefused) as refused:
            await w.routes.add(w.one_ctx, _KIND, w.theirs)
        said = str(refused.value)
        assert str(w.two.id) not in said and w.two.slug not in said
        assert refused.value.policy_id == "storage.tenant_routes"
        # Adding its own again is still no refusal.
        assert (await w.routes.add(w.one_ctx, _KIND, w.mine)).tenant_id == w.one.id

        assert await w.routes.remove_all(w.one_ctx) == 1
        assert await w.routes.resolve(_KIND, w.theirs) == w.two.id
        assert [r.key for r in await w.routes.list_routes(w.two_ctx)] == [w.theirs]

    run(scenario())


def test_an_unbound_connection_lists_no_route(ready, runtime) -> None:
    async def scenario() -> None:
        w = await _two(ready, runtime)
        # As on every tenant table, an unbound statement is an error and no row.
        for statement in ("select key from tenant_routes", "delete from tenant_routes"):
            with pytest.raises(Exception, match=_UNBOUND):
                await _sql(runtime, None, statement, fetch=statement.startswith("select"))

        async def named(session):
            # Naming the key the way the lookup does opens nothing for this role.
            await session.execute(
                "select set_config('kazsocial.tenant_id', %s, true), "
                "set_config('kazsocial.route_kind', %s, true), "
                "set_config('kazsocial.route_key', %s, true)",
                (str(UUID(int=0)), str(_KIND), w.theirs))
            return await session.fetch_all("select key from tenant_routes")

        assert await runtime.dispatcher_transaction(named) == []
        assert await w.routes.resolve(_KIND, w.theirs) == w.two.id
        assert await w.routes.resolve(_KIND, w.mine) == w.one.id

    run(scenario())


def test_a_webhook_routes_until_its_organisation_is_suspended(ready, runtime) -> None:
    async def scenario() -> None:
        w = await _two(ready, runtime)
        assert await w.routes.resolve(_KIND, w.mine) == w.one.id
        assert await w.routes.resolve(_KIND, uuid4().hex) is None
        assert await w.routes.resolve(RouteKind.CHAT_APP, w.mine) is None
        await w.stores.owner_tenants.set_status(w.one_ctx, TenantStatus.SUSPENDED, "made up")
        assert await w.routes.resolve(_KIND, w.mine) is None
        assert await w.routes.resolve(_KIND, w.theirs) == w.two.id

    run(scenario())


def test_every_table_with_a_tenant_id_forces_row_security(ready) -> None:
    """Asked of the migrated database, so a table added later is caught."""
    async def scenario() -> None:
        assert await ready.migrator.fetch_text(_UNFORCED) == ""
        await ready.migrator.execute("create table made_up_open (tenant_id uuid not null)")
        try:
            assert await ready.migrator.fetch_text(_UNFORCED) == "made_up_open"
        finally:
            await ready.migrator.execute("drop table made_up_open")

    run(scenario())


def test_the_lookup_works_for_an_owner_who_is_no_superuser(boss) -> None:
    async def scenario() -> None:
        migrator = PostgresMigrator({"dsn_ref": _OWNER, "secrets": boss.vault})
        await start(migrator, migrator)
        await prepare_runtime_role(migrator, "kazsocial_app", "made-up-app")
        boss.vault._values[_APP] = _as_role(boss.owner, "kazsocial_app", "made-up-app")
        owner = PostgresDatabase({"dsn_ref": _OWNER, "secrets": boss.vault})
        app = PostgresDatabase({"dsn_ref": _APP, "secrets": boss.vault})
        tenants = PostgresTenantStore({"database": owner})
        tenant = await tenants.create_tenant(TenantRequest(
            name="Routed Co", name_ar="شركة موجهة", slug="boss-routed", kind=TenantKind.COMPANY,
            owner_email="routed@boss.example.test",
        ))
        ctx = _system(tenant.id)
        routes = PostgresTenantRoutes({"database": app})
        key = uuid4().hex
        await routes.add(ctx, _KIND, key)
        assert await routes.resolve(_KIND, key) == tenant.id
        # The owner is bound by forced row security outside the lookup too.
        with pytest.raises(Exception, match=_UNBOUND):
            await _sql(owner, None, "select key from tenant_routes", fetch=True)

        async def after(session):
            await session.fetch_value("select kazsocial_route_tenant(%s, %s)", (str(_KIND), key))
            # The lookup left no name behind, so the owner still reads nothing.
            await session.execute(
                "select set_config('kazsocial.tenant_id', %s, true)", (str(UUID(int=0)),))
            return await session.fetch_all("select key from tenant_routes")

        assert await owner.dispatcher_transaction(after) == []
        await tenants.set_status(ctx, TenantStatus.SUSPENDED, "made up")
        assert await routes.resolve(_KIND, key) is None

    run(scenario())
