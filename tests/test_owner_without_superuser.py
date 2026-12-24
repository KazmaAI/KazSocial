"""The database's owner need not be a superuser.

Every other test connects the owner as Postgres's superuser, which skips row
security and every role check. Here the owner is an ordinary role with
CREATEROLE, as a managed database hands out.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial import start
from kazsocial.composition import prepare_runtime_role
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.storage.adapters import postgres
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresTenantStore
from kazsocial.modules.tenancy.ports import TenantKind, TenantRequest
from test_company_path import _listen
from test_start import MemoryVault, _as_role, _wait_and_create, run

_OWNER = "secret://00000000-0000-7000-8000-0000000000f1"
_APP = "secret://00000000-0000-7000-8000-0000000000f2"
_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "first_reply.py"


@pytest.fixture(scope="module")
def boss():
    """A fresh cluster, and a test database owned by a role that is no superuser.

    The vector extension is created once by the administrator: it is the one
    thing the owner may not be able to do.
    """
    target = _listen()
    if not target.owned:
        pytest.skip("Needs its own cluster: it creates cluster-wide roles.")
    try:
        admin = run(_wait_and_create(target.admin))

        async def make() -> None:
            import psycopg

            async with await psycopg.AsyncConnection.connect(admin, autocommit=True) as conn:
                await conn.execute(
                    "create role boss login password 'made-up-boss' "
                    "createrole nosuperuser nobypassrls"
                )
                await conn.execute("create database boss_test owner boss")
            async with await psycopg.AsyncConnection.connect(
                admin.replace("dbname=kazsocial_test", "dbname=boss_test"), autocommit=True,
            ) as conn:
                await conn.execute("create extension vector")

        run(make())
        owner = _as_role(admin.replace("dbname=kazsocial_test", "dbname=boss_test"),
                         "boss", "made-up-boss")
        vault = MemoryVault({_OWNER: owner})
        yield SimpleNamespace(owner=owner, vault=vault)
    finally:
        subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def test_an_owner_who_is_no_superuser_sets_the_database_up(boss) -> None:
    async def scenario() -> None:
        migrator = PostgresMigrator({"dsn_ref": _OWNER, "secrets": boss.vault})
        assert await migrator.fetch_text("select current_user") == "boss"
        assert await migrator.fetch_text(
            "select rolsuper or rolbypassrls from pg_roles where rolname = current_user") == "f"
        await start(migrator, migrator)
        await prepare_runtime_role(migrator, "kazsocial_app", "made-up-app")
        # Again, as after an upgrade: the role exists now.
        await prepare_runtime_role(migrator, "kazsocial_app", "made-up-app")

        tenants = PostgresTenantStore({
            "database": PostgresDatabase({"dsn_ref": _OWNER, "secrets": boss.vault}),
        })
        tenant = await tenants.create_tenant(TenantRequest(
            name="Made Up Co", name_ar="شركة وهمية", slug="boss-made", kind=TenantKind.COMPANY,
            owner_email="owner@boss.example.test",
        ))
        boss.vault._values[_APP] = _as_role(boss.owner, "kazsocial_app", "made-up-app")
        users = PostgresUserStore({
            "database": PostgresDatabase({"dsn_ref": _APP, "secrets": boss.vault}),
        })
        assert (await users.find_by_email("owner@boss.example.test")) is not None
        person = await users.create_user("second@boss.example.test", "Second", Locale.EN)
        assert (await users.get_user(person.id)).email == "second@boss.example.test"
        assert tenant.slug == "boss-made"

    run(scenario())


def test_the_first_reply_script_runs_with_that_owner(boss, tmp_path) -> None:
    """After the test above, or alone: the script migrates what is not there."""
    dsn = tmp_path / "owner.dsn"
    dsn.write_text(boss.owner, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(_SCRIPT), str(dsn)], capture_output=True, check=False,
        timeout=300, env={**os.environ, "PYTHONUTF8": "1"},
    )
    said = done.stdout.decode("utf-8", "replace")
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-3000:]
    assert "replied: " in said


def test_a_later_migration_reaches_stored_rows_and_forces_them_again(boss, tmp_path) -> None:
    """Forced row security must not turn an upgrade's update into nothing."""
    async def scenario() -> None:
        migrator = PostgresMigrator({"dsn_ref": _OWNER, "secrets": boss.vault})
        started = await start(migrator, migrator)
        tenants = PostgresTenantStore({
            "database": PostgresDatabase({"dsn_ref": _OWNER, "secrets": boss.vault}),
        })
        tenant = await tenants.create_tenant(TenantRequest(
            name="Kept Co", name_ar="شركة باقية", slug="boss-kept", kind=TenantKind.COMPANY,
            owner_email="kept@boss.example.test",
        ))
        profiles = load_registered(started.modules)
        written: list[str] = []
        apply_profile(
            profiles["profiles.company"], profiles, started.modules, started.registries,
            str(tenant.id), written.append,
        )
        await migrator.execute(written[0])
        stored = await migrator.fetch_text(
            f"select kazsocial_tenant_settings_json('{tenant.id}'::uuid)::text")
        assert "governor.public_approval" in stored
        assert await migrator.fetch_text(
            f"select kazsocial_tenant_option_choices_json('{tenant.id}'::uuid)::text") != "[]"

        later = tmp_path / "9999_later.sql"
        later.write_text(
            "create table boss_seen (n bigint);\n"
            "with changed as (update tenant_settings set value = value returning 1)\n"
            "insert into boss_seen select count(*) from changed;\n",
            encoding="utf-8",
        )
        item = SimpleNamespace(
            path=later, source="storage", version="9999", name="later", checksum="x",
            label="storage/9999_later",
        )
        conn = await postgres._open(migrator.config)
        try:
            await conn.set_autocommit(True)
            await migrator._apply_one(conn, item)
        finally:
            await conn.close()
        assert int(await migrator.fetch_text("select n from boss_seen")) > 0
        # Only the table of organisations is left unforced, as it was made.
        assert await migrator.fetch_text(
            "select string_agg(relname, ',' order by relname) from pg_class "
            "where relrowsecurity and not relforcerowsecurity") == "tenants"
        await migrator.execute("drop table boss_seen")
        await migrator.execute("delete from schema_migrations where version = '9999'")

    run(scenario())


@pytest.mark.parametrize("guide", ["10-developer-guide.md", "10-developer-guide.ar.md"])
def test_the_printed_add_module_example_runs(boss, guide) -> None:
    """The guide's own code, run as printed against this database."""
    text = (_SCRIPT.parents[1] / "docs" / guide).read_text(encoding="utf-8")
    (block,) = re.findall(r"```python database\n(.*?)```", text, re.DOTALL)
    scope: dict[str, object] = {"__name__": "guide_example"}
    exec(block, scope)

    async def ready() -> str:
        migrator = PostgresMigrator({"dsn_ref": _OWNER, "secrets": boss.vault})
        started = await start(migrator, migrator)
        tenants = PostgresTenantStore({
            "database": PostgresDatabase({"dsn_ref": _OWNER, "secrets": boss.vault}),
        })
        slug = "guide-" + uuid4().hex[:8]
        tenant = await tenants.create_tenant(TenantRequest(
            name="Guide Co", name_ar="شركة الدليل", slug=slug, kind=TenantKind.COMPANY,
            owner_email=f"{slug}@boss.example.test",
        ))
        profiles = load_registered(started.modules)
        written: list[str] = []
        apply_profile(
            profiles["profiles.company"], profiles, started.modules, started.registries,
            str(tenant.id), written.append,
        )
        await migrator.execute(written[0])
        return str(tenant.id)

    tenant = run(ready())
    scope["add_one"](boss.owner, tenant, "i18n")

    async def check() -> None:
        import psycopg

        async with await psycopg.AsyncConnection.connect(boss.owner) as conn:
            await conn.execute("select set_config('kazsocial.tenant_id', %s, false)", (tenant,))
            row = await (await conn.execute(
                "select enabled from profile_modules where module_id = 'i18n'")).fetchone()
            assert row is not None and row[0] is True

    run(check())
