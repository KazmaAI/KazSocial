"""X's post ledger in Postgres: reserve, confirm, release, duplicates.

Needs a Postgres with pgvector: ``KAZSOCIAL_TEST_DATABASE`` names a server,
otherwise the fixture starts its own container on 127.0.0.1 and removes it.
A fresh ``kazsocial_test_*`` database is made for the module and dropped
afterwards. These tests are not run on this PC (the owner forbids it); they
run in January, and every one of them is traced by hand through the adapter.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import psycopg
from psycopg.conninfo import make_conninfo
import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import KazSocialError, QuotaExceeded
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.networks.x.adapters.quota_ledger import PostgresXQuotaLedger
from kazsocial.modules.networks.x.ports import (
    XPostRef, XPublicationKind, XQuotaPolicy, XQuotaReservation,
)
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from test_start import MemoryVault, _as_role, run

_REF = "secret://00000000-0000-7000-8000-0000000000e1"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000e2"
_PASSWORD = "x-ledger-test-password"

_TENANT = TenantId(UUID("00000000-0000-7000-8000-0000000000a1"))
_APP = UUID("00000000-0000-7000-8000-0000000000a2")
_POST_1 = XPostRef("1800000000000000001")
_POST_2 = XPostRef("1800000000000000002")


def _ctx() -> Context:
    return Context(tenant_id=_TENANT, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="x-ledger-test")


@pytest.fixture(scope="module")
def database():
    named = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    container = None
    if not named:
        container = f"kazsocial-x-ledger-{uuid4().hex[:8]}"
        proc = subprocess.run(
            ["docker", "run", "-d", "--name", container, "--rm", "-p", "127.0.0.1::5432",
             "-e", f"POSTGRES_PASSWORD={_PASSWORD}", "pgvector/pgvector:pg18"],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise AssertionError((proc.stderr or proc.stdout)[-500:])
        binding = subprocess.run(
            ["docker", "port", container, "5432"], capture_output=True, text=True, check=False,
        ).stdout.strip().splitlines()[0]
        if not binding.startswith("127.0.0.1:"):
            raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
        port = binding.rsplit(":", 1)[1]
        named = f"host=127.0.0.1 port={port} dbname=postgres user=postgres password={_PASSWORD}"
    admin = psycopg.connect(named, autocommit=True)
    database_name = f"kazsocial_test_x_ledger_{uuid4().hex[:8]}"
    assert "test" in database_name.lower()
    try:
        admin.execute(f"create database {database_name}")
        test_dsn = make_conninfo(named, dbname=database_name)
        vault = MemoryVault({_REF: test_dsn})
        migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
        run(migrator.apply())
        exists = run(migrator.fetch_text("select 1 from pg_roles where rolname = 'kazsocial_app'"))
        role = (
            f"alter role kazsocial_app password '{_PASSWORD}' nosuperuser nobypassrls"
            if exists == "1"
            else f"create role kazsocial_app login password '{_PASSWORD}' nosuperuser nobypassrls"
        )
        run(migrator.execute(role))
        run(migrator.execute("grant usage on schema public to kazsocial_app"))
        run(migrator.execute("grant select, insert, update, delete on all tables in schema public to kazsocial_app"))
        run(migrator.execute("grant execute on all functions in schema public to kazsocial_app"))
        app_dsn = _as_role(test_dsn, "kazsocial_app", _PASSWORD)
        vault._values[_APP_REF] = app_dsn
        db = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        adapter = PostgresXQuotaLedger({"database": db})

        async def install():
            async def work(session):
                await session.execute(
                    "insert into x_apps (id, tenant_id, name, workspace_id, environment, api_plan) "
                    "values (%s, %s, %s, null, 'development', 'basic') "
                    "on conflict (tenant_id, id) do nothing",
                    (_APP, _TENANT, "x-ledger test app"),
                )
            await db.transaction(_ctx(), work)

        run(install())

        def new_account() -> UUID:
            account = uuid4()

            async def work(session):
                await session.execute(
                    "insert into x_account_details (id, tenant_id, network, x_app_id, automated_label) "
                    "values (%s, %s, 'x.network', %s, 'unknown')",
                    (account, _TENANT, _APP),
                )
            run(db.transaction(_ctx(), work))
            return account

        try:
            yield SimpleNamespace(database=db, adapter=adapter, tenant=_TENANT, app=_APP,
                                  new_account=new_account)
        finally:
            run(db.close())
            admin.execute(f'drop database {database_name} with (force)')
    finally:
        admin.close()
        if container:
            subprocess.run(["docker", "stop", container], capture_output=True, check=False)


def _reserve(adapter, account, text: str, at: datetime,
             kind: XPublicationKind = XPublicationKind.POST):
    return run(adapter.reserve(_ctx(), account, kind, text, at=at))


def test_reserve_holds_a_slot_and_counts_it(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    reservation = _reserve(adapter, account, "made-up post one", now)
    assert isinstance(reservation, XQuotaReservation)
    assert reservation.reserved_at == now
    assert reservation.expires_at == now + timedelta(minutes=10)
    # A reservation holds capacity: it counts as used.
    status = run(adapter.quota_status(_ctx(), account))
    assert status.used == 1
    assert status.limit is None
    assert status.near_limit is False
    assert run(adapter.count_since(_ctx(), account, now - timedelta(hours=1))) == 1


def test_quota_cap_stops_at_the_limit(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    run(adapter.set_quota_policy(_ctx(), account, XQuotaPolicy(posts_per_24h=1)))
    first = _reserve(adapter, account, "post one", now)
    run(adapter.confirm(_ctx(), first.id, _POST_1))
    status = run(adapter.quota_status(_ctx(), account))
    assert status.used == 1
    assert status.limit == 1
    assert status.monthly_posts_cap is None
    with pytest.raises(QuotaExceeded) as exc:
        _reserve(adapter, account, "post two", now)
    assert exc.value.quota == "posts_per_24h"
    # The refused reservation kept nothing: releasing frees the slot.
    run(adapter.release(_ctx(), first.id, "changed my mind"))
    second = _reserve(adapter, account, "post two", now)
    assert isinstance(second, XQuotaReservation)


def test_confirm_and_release_rules(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    reservation = _reserve(adapter, account, "text one", now)
    run(adapter.confirm(_ctx(), reservation.id, _POST_1))
    run(adapter.confirm(_ctx(), reservation.id, _POST_1))  # safe to repeat
    with pytest.raises(KazSocialError):
        run(adapter.confirm(_ctx(), reservation.id, _POST_2))  # another post id
    other = _reserve(adapter, account, "text two", now)
    run(adapter.release(_ctx(), other.id, "never sent"))  # safe to repeat
    run(adapter.release(_ctx(), other.id, "never sent"))
    with pytest.raises(KazSocialError):
        run(adapter.release(_ctx(), reservation.id, "no"))  # confirmed is never released
    assert run(adapter.count_since(_ctx(), account, now - timedelta(hours=1))) == 1
    with pytest.raises(KazSocialError):
        run(adapter.confirm(_ctx(), UUID(int=0), _POST_1))  # no such reservation
    with pytest.raises(KazSocialError):
        run(adapter.release(_ctx(), UUID(int=0), "no"))  # no such reservation


def test_deleted_post_still_counts(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    reservation = _reserve(adapter, account, "text one", now)
    run(adapter.confirm(_ctx(), reservation.id, _POST_1))
    assert run(adapter.mark_post_deleted(_ctx(), account, _POST_1)) is True
    assert run(adapter.mark_post_deleted(_ctx(), account, _POST_1)) is False
    assert run(adapter.count_since(_ctx(), account, now - timedelta(hours=1))) == 1
    status = run(adapter.quota_status(_ctx(), account))
    assert status.used == 1  # a deleted post still counts


def test_record_external_counts(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    run(adapter.record_external(_ctx(), account, XPublicationKind.REPLY, _POST_1,
                                "a made-up reply", at=now))
    assert run(adapter.count_since(_ctx(), account, now - timedelta(hours=1))) == 1
    run(adapter.record_external(_ctx(), account, XPublicationKind.REPLY, _POST_1,
                                "a made-up reply", at=now))  # same post: no second count
    assert run(adapter.count_since(_ctx(), account, now - timedelta(hours=1))) == 1


def test_duplicate_detection(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=3)
    first = _reserve(adapter, account, "\u0645\u0631\u062d\u0628\u0627 \u0628\u0644\u0627\u062f\u064a\u0646", old)
    run(adapter.confirm(_ctx(), first.id, _POST_1))
    # Folded text matches across case and Arabic letter forms, inside the window.
    match = run(adapter.find_duplicate(_ctx(), account,
                                       "\u0645\u0631\u062d\u062a\u062b\u0627 \u0628\u0644\u0627\u062f\u064a\u0646",
                                       timedelta(days=7)))
    assert match is not None
    assert match.post == _POST_1
    assert match.created_at == old
    # The same text is too old for a one-day window.
    assert run(adapter.find_duplicate(_ctx(), account,
                                      "\u0645\u0631\u062d\u0628\u0627 \u0628\u0644\u0627\u062f\u064a\u0646",
                                      timedelta(days=1))) is None
    assert run(adapter.find_duplicate(_ctx(), account, "something else entirely",
                                      timedelta(days=7))) is None


def test_two_reservations_for_the_last_place(database: SimpleNamespace) -> None:
    # Two reservations at once can never both take the last place.
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    run(adapter.set_quota_policy(_ctx(), account, XQuotaPolicy(posts_per_24h=1)))

    async def both() -> tuple[object, ...]:
        return await asyncio.gather(
            adapter.reserve(_ctx(), account, XPublicationKind.POST, "first", at=now),
            adapter.reserve(_ctx(), account, XPublicationKind.POST, "second", at=now),
            return_exceptions=True,
        )

    results = run(both())
    successes = [result for result in results if isinstance(result, XQuotaReservation)]
    failures = [result for result in results if isinstance(result, QuotaExceeded)]
    assert len(successes) == 1 and len(failures) == 1, results
    assert failures[0].quota == "posts_per_24h"
    run(adapter.release(_ctx(), successes[0].id, "free it"))
    third = _reserve(adapter, account, "third", now)
    assert isinstance(third, XQuotaReservation)


def test_quota_history_pages(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    ids = []
    for offset, text in enumerate(("one", "two", "three")):
        reservation = _reserve(adapter, account, text, now + timedelta(seconds=offset))
        run(adapter.confirm(_ctx(), reservation.id, XPostRef(f"180000000000000001{offset}")))
        ids.append(reservation.id)
    page = run(adapter.quota_history(_ctx(), account, PageRequest(limit=2)))
    assert len(page.items) == 2
    assert page.next_cursor is not None
    assert page.items[0].created_at > page.items[1].created_at
    second = run(adapter.quota_history(_ctx(), account,
                                       PageRequest(cursor=page.next_cursor, limit=2)))
    assert len(second.items) == 1
    assert second.next_cursor is None
    assert {item.id for item in second.items} == {ids[0]}


def test_reads_are_counted(database: SimpleNamespace) -> None:
    adapter = database.adapter
    account = database.new_account()
    now = datetime.now(timezone.utc)
    run(adapter.record_read(_ctx(), account, "timeline", 4))
    run(adapter.record_read(_ctx(), account, "timeline", 6))
    assert run(adapter.reads_since(_ctx(), account, now - timedelta(hours=1))) == 10
    assert run(adapter.reads_since(_ctx(), account, now + timedelta(hours=1))) == 0
    status = run(adapter.quota_status(_ctx(), account))
    assert status.reads_used == 10
    assert status.reads_cap is None


def test_failed_read_raises(database: SimpleNamespace) -> None:
    # A failed read raises: it is never "quota is free".
    class _Gone:
        async def transaction(self, ctx, work):
            raise OSError("the database is gone")

    adapter = PostgresXQuotaLedger({"database": _Gone()})
    with pytest.raises(OSError):
        _reserve(adapter, database.new_account(), "text", datetime.now(timezone.utc))
