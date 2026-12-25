"""The first organisation is made once, from the page, guarded by the code the
server printed. Two tries at the same moment make one. Real Postgres.

Set ``KAZSOCIAL_TEST_DATABASE``, or ``KAZSOCIAL_TEST_PG_CONTAINER``. A container
that publishes no port is reached through ``docker exec``; no container is started.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from kazsocial.kernel.i18n import Locale
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.tenancy.adapters.first_use import FirstOrganisation
from kazsocial.modules.tenancy.ports import TenantKind, TenantRequest
from test_organisation_settings import _admin
from test_schema_postgres import require_test_database
from test_start import MemoryVault, _wait_and_create, run

_REF = "secret://00000000-0000-7000-8000-0000000000f6"
CODE = "made-up-setup-code"
PASSWORD = "made-up-password-1"


def _request(email: str) -> TenantRequest:
    return TenantRequest(
        name="Made up", kind=TenantKind.COMPANY, owner_email=email,
        name_ar="جهة مختلقة", default_locale=Locale.EN)


@pytest.fixture(scope="module")
def ready():
    database = run(_wait_and_create(_admin()))
    run(_empty(database))
    vault = MemoryVault({_REF: database})
    migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
    from kazsocial import start

    started = run(start(migrator, migrator))
    owner = PostgresDatabase({"dsn_ref": _REF, "secrets": vault})
    yield SimpleNamespace(owner=owner, started=started)
    run(owner.close())


async def _empty(dsn: str) -> None:
    import psycopg

    async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as conn:
        name = (await (await conn.execute("select current_database()")).fetchone())[0]
        require_test_database(name)
        await conn.execute("drop schema if exists public cascade")
        await conn.execute("create schema public")


def test_two_first_organisations_at_once_make_one_and_the_code_is_not_shown(ready) -> None:
    caught: list[str] = []

    class Grab(logging.Handler):
        def emit(self, record):
            caught.append(record.getMessage())

    handler = Grab()
    logging.getLogger().addHandler(handler)

    async def scenario() -> None:
        maker = FirstOrganisation(ready.owner)
        assert await maker.open() is True
        code = await maker.issue()
        assert code and code != CODE
        held = await _value(ready.owner, "select code_hash from setup_codes")
        assert code not in str(held)
        with pytest.raises(Exception) as bad:
            await maker.create(_request("one@example.test"), "not-the-code", PASSWORD, "profiles.personal")
        assert "not-the-code" not in str(bad.value)
        assert await _owners(ready.owner) == 0

        async def once(email: str):
            return await maker.create(_request(email), code, PASSWORD, "profiles.personal")

        # The same code, at the same moment. One organisation.
        results = await _gather(once("owner@example.test"), once("owner@example.test"))
        made = [item for item in results if not isinstance(item, Exception)]
        refused = [item for item in results if isinstance(item, Exception)]
        assert len(made) == 1 and len(refused) == 1, results
        assert await _owners(ready.owner) == 1
        assert await maker.open() is False
        shown = str(made[0])
        assert code not in shown and PASSWORD not in shown
        assert code not in "\n".join(caught) and PASSWORD not in "\n".join(caught)
        with pytest.raises(Exception):
            await maker.create(_request("later@example.test"), code, PASSWORD, "profiles.personal")
        assert await _owners(ready.owner) == 1

    try:
        run(scenario())
    finally:
        logging.getLogger().removeHandler(handler)


async def _gather(first, second):
    import asyncio

    return await asyncio.gather(first, second, return_exceptions=True)


_OWNERS = (
    "select count(distinct m.tenant_id) from members m "
    "join member_roles g on g.tenant_id = m.tenant_id and g.member_id = m.id "
    "join roles r on r.tenant_id = g.tenant_id and r.id = g.role_id "
    "where r.key = 'owner' and m.status = 'active'"
)


async def _owners(database):
    return await _value(database, _OWNERS)


async def _value(database, sql: str):
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import new_id

    ctx = Context(tenant_id=new_id(), actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="t")

    async def work(session):
        return await session.fetch_value(sql)

    return await database.transaction(ctx, work)


def test_the_page_is_closed_in_the_answer_when_an_organisation_exists(ready) -> None:
    """The public route says the page is shut, and it does not repeat a code."""
    from kazsocial.api.handlers import Deps
    from kazsocial.api.http import Application
    from kazsocial.modules.effects.services.idempotency import IdempotencyService
    from kazsocial.modules.security.adapters.rate_limit import InProcessRateLimiter
    from test_web_api import ORIGIN, Keys, _call

    async def scenario() -> None:
        maker = FirstOrganisation(ready.owner)
        app = Application(Deps(
            public_origin=ORIGIN, limiter=InProcessRateLimiter({}),
            sessions=SimpleNamespace(resolve=_never), members=SimpleNamespace(),
            may=_yes, idempotency=IdempotencyService(Keys()), first_use=maker))
        status, _, body = await _call(app, "GET", "/v1/first-organisation", cookie=False)
        assert status == 200 and body == {"open": False}
        status, _, body = await _call(app, "POST", "/v1/first-organisation", {
            "code": "made-up", "name": "Other", "name_ar": "أخرى",
            "email": "other@example.test", "password": PASSWORD, "again": PASSWORD,
            "kind": "company", "language": "en", "profile": "profiles.personal",
        }, cookie=False)
        shown = str(body)
        assert status == 409 and "made-up" not in shown and PASSWORD not in shown
        assert await _owners(ready.owner) == 1

    run(scenario())


async def _never(token):
    return None


async def _yes(ctx, member_id, permission, workspace_id):
    return True
