"""The reads another module gets as SQL functions, and the guard on a held purge.

Real Postgres, both database roles. Every name is made up.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from kazsocial.modules.storage.adapters.postgres import PostgresDatabase

from test_company_path import ready  # noqa: F401  (the module fixture)
from test_setup_calls import _member, _organisation, _stores
from test_start import run


async def _ask(ready, ctx, sql: str, args: tuple = ()) -> list:
    """One statement as the runtime's role, with the organisation bound."""

    async def work(session):
        return await session.fetch_all(sql, args)

    return [dict(row) for row in await ready.app.transaction(ctx, work)]


async def _as_owner(ready, ctx, sql: str, args: tuple = ()) -> list:
    async def work(session):
        return await session.fetch_all(sql, args)

    owner = PostgresDatabase(dict(ready.migrator.config))
    return [dict(row) for row in await owner.transaction(ctx, work)]


async def _one(ready, ctx, sql: str, args: tuple = ()):
    rows = await _ask(ready, ctx, sql, args)
    return next(iter(rows[0].values())) if rows else None


async def _two(ready):
    s = _stores(ready)
    first = await _organisation(s)
    second = await _organisation(s)
    member = await _member(s, first[2], "reviewer")
    return s, first, second, member


def test_each_function_gives_what_the_direct_read_gave(ready) -> None:
    async def scenario() -> None:
        _s, (one, ctx, _owner), _two_, member = await _two(ready)
        direct = ready.migrator.fetch_text
        assert await _one(ready, ctx, "select kazsocial_tenant_timezone(%s)", (one.id,)) == (
            await direct(f"select timezone from tenants where id = '{one.id}'"))
        assert await _one(ready, ctx, "select kazsocial_tenant_has_files(%s)", (one.id,)) is False
        role = await direct(
            f"select id::text from roles where tenant_id = '{one.id}' and key = 'reviewer'")
        assert str(await _one(ready, ctx, "select kazsocial_role_id('reviewer')")) == role
        assert await _one(
            ready, ctx, "select kazsocial_role_keys(array[cast(%s as uuid)])", (role,),
        ) == ["reviewer"]
        ids = {str(row["id"]) for row in await _ask(
            ready, ctx, "select id from kazsocial_member_ids(%s)", (one.id,))}
        assert ids == set((await direct(
            "select string_agg(id::text, ',') from members "
            f"where tenant_id = '{one.id}'")).split(","))
        assert str(await _one(
            ready, ctx, "select (kazsocial_member_row(%s, %s)).user_id", (one.id, member.id),
        )) == str(member.user_id)
        assert await _one(
            ready, ctx, "select kazsocial_user_is_member(%s, %s)", (one.id, member.user_id)) is True
        holders = await _ask(
            ready, ctx, "select kazsocial_role_holder_users(%s, %s) as id", (one.id, role))
        assert [str(row["id"]) for row in holders] == [str(member.user_id)]
        # These run inside identity's own functions, as the owner.
        for function in ("kazsocial_user_row", "kazsocial_locked_user"):
            rows = await _as_owner(
                ready, ctx, f"select ({function}(%s)).status as status", (member.user_id,))
            assert rows[0]["status"] == "active"
        rows = await _as_owner(
            ready, ctx, "select (kazsocial_locked_tenant(%s)).slug as slug", (one.id,))
        assert rows[0]["slug"] == one.slug
        active = {str(row["id"]) for row in await _as_owner(
            ready, ctx, "select kazsocial_active_tenant_ids() as id")}
        assert str(one.id) in active

    run(scenario())


def test_one_organisation_never_sees_another_one(ready) -> None:
    async def scenario() -> None:
        _s, (_one_, first, _o), (other, second, _p), _member_ = await _two(ready)
        theirs = await _one(
            ready, second, "select id from kazsocial_member_ids(%s) limit 1", (other.id,))
        role = await _one(ready, second, "select kazsocial_role_id('reviewer')")
        for sql, args, empty in (
            ("select kazsocial_tenant_timezone(%s)", (other.id,), None),
            ("select (kazsocial_member_row(%s, %s)).user_id", (other.id, theirs), None),
            ("select kazsocial_role_keys(array[cast(%s as uuid)])", (role,), []),
            ("select count(*) from kazsocial_member_ids(%s)", (other.id,), 0),
            ("select count(*) from kazsocial_role_holder_users(%s, %s)", (other.id, role), 0),
        ):
            assert await _one(ready, first, sql, args) == empty, sql
        seen = await _ask(ready, first, "select kazsocial_active_tenant_ids() as id")
        assert str(other.id) not in {str(row["id"]) for row in seen}

    run(scenario())


async def _due(ready, ctx) -> None:
    await ready.migrator.execute(
        f"update tenants set delete_after = now() - interval '1 day' where id = '{ctx.tenant_id}'")


async def _hold(ready, ctx) -> None:
    await ready.migrator.execute(
        "insert into legal_holds (id, tenant_id, name, reason, data_classes) values "
        f"('{uuid4()}', '{ctx.tenant_id}', 'h', 'r', array['drafts'])")


async def _left(ready, ctx) -> str:
    return await ready.migrator.fetch_text(
        "select (select status from tenants where id = t.id) || ' ' "
        "|| (select count(*) from members where tenant_id = t.id) || ' ' "
        "|| (select count(*) from roles where tenant_id = t.id) "
        f"from tenants t where t.id = '{ctx.tenant_id}'")


async def _purge(ready, ctx) -> None:
    await _as_owner(ready, ctx, "select kazsocial_begin_purge(%s, true, 't')", (ctx.tenant_id,))
    await _as_owner(ready, ctx, "select kazsocial_purge_tenant(%s, 't')", (ctx.tenant_id,))


@pytest.mark.parametrize("begun", [False, True])
def test_a_held_purge_stops_before_anything_is_deleted(ready, begun: bool) -> None:
    async def scenario() -> None:
        _s, (_one_, ctx, _o), _second, _member_ = await _two(ready)
        await _due(ready, ctx)
        if begun:
            # Marked deleted already: the hold placed afterwards still stops it.
            await _as_owner(
                ready, ctx, "select kazsocial_begin_purge(%s, true, 't')", (ctx.tenant_id,))
        await _hold(ready, ctx)
        before = await _left(ready, ctx)
        function = "kazsocial_purge_tenant(%s, 't')" if begun else (
            "kazsocial_begin_purge(%s, true, 't')")
        with pytest.raises(Exception, match="legal hold"):
            await _as_owner(ready, ctx, f"select {function}", (ctx.tenant_id,))
        assert await _left(ready, ctx) == before

    run(scenario())


def test_two_purges_at_once(ready) -> None:
    async def scenario() -> None:
        _s, (_one_, first, _o), (_other, second, _p), _member_ = await _two(ready)
        await _due(ready, first)
        await _due(ready, second)
        # The same organisation twice, and another beside it.
        done = await asyncio.gather(
            _purge(ready, first), _purge(ready, first), _purge(ready, second),
            return_exceptions=True)
        assert done == [None, None, None]
        for ctx in (first, second):
            assert await _left(ready, ctx) == "deleted 0 0"

    run(scenario())


def test_a_purge_waits_for_the_installation_lock_and_locks_no_table(ready) -> None:
    """One open transaction holds the purge lock. A purge of another organisation waits.

    While it waits it has locked no table. Releasing the lock lets it finish.
    """

    async def scenario() -> None:
        import psycopg

        _stores, (_one, _first, _owner), (_other, second, _person), _member = await _two(ready)
        await _due(ready, second)
        await _as_owner(
            ready, second, "select kazsocial_begin_purge(%s, true, 't')", (second.tenant_id,))
        dsn = await ready.migrator.config["secrets"].reveal(ready.migrator.config["dsn_ref"])
        holder = await psycopg.AsyncConnection.connect(dsn)
        purge = None
        try:
            await holder.execute(
                "select pg_advisory_xact_lock(hashtextextended('kazsocial.purge', 0))")
            purge = asyncio.create_task(_as_owner(
                ready, second, "select kazsocial_purge_tenant(%s, 't')", (second.tenant_id,)))
            pid = ""
            for _ in range(100):
                if purge.done():
                    error = purge.exception()
                    raise AssertionError(
                        "the purge did not wait for the installation lock: "
                        f"{error or 'it finished'}")
                pid = await ready.migrator.fetch_text(
                    "select coalesce((select l.pid::text from pg_locks l "
                    "where l.locktype = 'advisory' and not l.granted and l.objsubid = 1 "
                    "and l.classid = ((hashtextextended('kazsocial.purge', 0) >> 32) "
                    "& 4294967295)::oid "
                    "and l.objid = (hashtextextended('kazsocial.purge', 0) "
                    "& 4294967295)::oid limit 1), '')")
                if pid:
                    break
                await asyncio.sleep(0.05)
            if not pid:
                raise AssertionError("the purge did not wait for the installation lock")
            tables = await ready.migrator.fetch_text(
                "select count(*)::text from pg_locks l "
                "join pg_class c on c.oid = l.relation "
                "join pg_namespace n on n.oid = c.relnamespace "
                f"where l.pid = {int(pid)} and l.locktype = 'relation' "
                "and n.nspname = 'public'")
            assert tables == "0", tables
            await holder.rollback()
            await asyncio.wait_for(purge, 25)
            assert await _left(ready, second) == "deleted 0 0"
        finally:
            if purge is not None and not purge.done():
                purge.cancel()
                try:
                    await purge
                except (asyncio.CancelledError, Exception):
                    pass
            await holder.rollback()
            await holder.close()

    run(scenario())
