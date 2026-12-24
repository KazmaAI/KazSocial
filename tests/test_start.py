"""Start: registries, migrations, then the rules. A failed step does not serve.

The database is reached through psycopg. A disposable pgvector Postgres 18
container publishes its port on 127.0.0.1 only, unless KAZSOCIAL_TEST_DATABASE
names one. The connection string stays in a vault double. No other network.
"""

from __future__ import annotations

import asyncio
import os
import selectors
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.adapters.postgres import PostgresMigrator, _up_to, sql_statements

def run(coro):
    """Run *coro* on a loop psycopg can use. Windows' default loop cannot."""
    if sys.platform == "win32":
        loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        return asyncio.run(coro, loop_factory=loop)
    return asyncio.run(coro)


_CONTAINER = f"kazsocial-pg18-driver-{uuid.uuid4().hex[:10]}"
_MIGRATION_REF = "secret://00000000-0000-7000-8000-0000000000d1"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000d2"


class MemoryVault:
    """A vault double. The connection string is not in the adapter config."""

    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    async def reveal_connection(self, ref: str) -> str:
        return await self.reveal(ref)

    async def reveal(self, ref: str) -> str:
        try:
            return self._values[ref]
        except KeyError as exc:
            raise ConfigError("The vault has no such reference.") from exc

    async def resolve(self, ctx: object, ref: object) -> SecretValue:
        """SecretStorePort.resolve. The approval desk uses this, not reveal."""
        del ctx
        key = ref.uri() if hasattr(ref, "uri") else str(ref)
        try:
            return SecretValue(self._values[key])
        except KeyError as exc:
            raise ConfigError("The vault has no such reference.") from exc


def test_a_function_body_stays_one_statement() -> None:
    """A semicolon inside a PL/pgSQL body does not end the migration statement."""
    sql = (
        "create function f() returns void language plpgsql as $$\n"
        "begin\n  perform 1;\nend;\n$$;\nselect 1;\n"
    )
    parts = sql_statements(sql)
    assert len(parts) == 2
    assert "perform 1;" in parts[0]
    assert parts[1] == "select 1"
    commented = sql_statements("-- keep; this\nselect 1;")
    assert len(commented) == 1
    assert commented[0].endswith("select 1")


def test_a_literal_connection_is_refused() -> None:
    """A DSN in the config is not a vault reference, so the adapter does not connect."""
    migrator = PostgresMigrator({"dsn_ref": "host=127.0.0.1 password=hunter2"})
    with pytest.raises(ConfigError, match="مرجع"):
        run(migrator.fetch_text("select 1"))


def test_a_target_limits_what_would_be_applied() -> None:
    """A named target applies only the files up to it. An unknown name is refused."""
    files = [SimpleNamespace(label=name) for name in ("a", "b", "c")]
    assert [item.label for item in _up_to(files, files, "b")] == ["a", "b"]
    assert _up_to(files, files[2:], "b") == []
    with pytest.raises(ConfigError, match="لا ترحيل"):
        _up_to(files, files, "missing")


def test_a_changed_migration_is_not_applied() -> None:
    """The runner refuses before apply when an applied file no longer matches."""

    class Migrations:
        def __init__(self) -> None:
            self.applied = False

        async def verify(self) -> list[str]:
            return ["storage/0001_storage: the file changed after it was applied"]

        async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[object]:
            self.applied = True
            return []

    from kazsocial.modules.storage.services.migrations import MigrationRunner

    port = Migrations()
    with pytest.raises(ConfigError, match="لن يرحّل"):
        run(MigrationRunner(port).upgrade())
    assert port.applied is False


def test_a_broken_registry_refuses_before_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Registries are built first. A broken one does not migrate and does not serve."""
    import kazsocial.kernel.registry as registry
    import kazsocial.modules.profiles.services.profiles as profiles
    from kazsocial import start
    from kazsocial.modules.profiles.services.profiles import StartRefused

    def boom(_modules: object) -> None:
        raise ConfigError("bad declarations")

    monkeypatch.setattr(registry, "registries_at_start", boom)
    monkeypatch.setattr(profiles, "registries_at_start", boom)
    seen: list[str] = []

    class Migrations:
        async def verify(self) -> list[str]:
            seen.append("verify")
            return []

        async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[object]:
            seen.append("apply")
            return []

    with pytest.raises(StartRefused, match="لن يعمل") as caught:
        run(start(Migrations(), object()))
    assert seen == []
    assert caught.value.__cause__ is not None


def test_a_long_request_timeout_refuses_before_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """A request that can outlive a stale delivery does not migrate and does not serve."""
    import kazsocial.kernel.gates as gates
    from kazsocial import start
    from kazsocial.modules.profiles.services.profiles import StartRefused

    from kazsocial.kernel.diagnostics import note

    monkeypatch.setattr(
        gates, "request_window_problems",
        lambda files: [note(
            "request_window",
            "security/adapters/http.py:1 timeout 60 meets the stale mark 60",
        )],
    )
    seen: list[str] = []

    class Migrations:
        async def verify(self) -> list[str]:
            seen.append("verify")
            return []

        async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[object]:
            seen.append("apply")
            return []

    with pytest.raises(StartRefused, match="stale delivery") as caught:
        run(start(Migrations(), object()))
    assert seen == []
    assert caught.value.__cause__ is not None


def test_start_uses_the_problem_code_not_the_english(monkeypatch: pytest.MonkeyPatch) -> None:
    """A sentence that contains the old words is not the window. The code is."""
    import kazsocial.kernel.gates as gates
    from kazsocial import start
    from kazsocial.kernel.diagnostics import note
    from kazsocial.modules.profiles.services.profiles import StartRefused

    monkeypatch.setattr(
        gates, "request_window_problems",
        lambda files: ["a plain string that mentions a stale mark"],
    )

    class Migrations:
        async def verify(self) -> list[str]:
            return []

        async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[object]:
            return []

    with pytest.raises(StartRefused) as caught:
        run(start(Migrations(), object()))
    assert "stale delivery" not in str(caught.value)

    monkeypatch.setattr(
        gates, "request_window_problems",
        lambda files: [note("request_window", "the clock is the problem")],
    )
    with pytest.raises(StartRefused, match="stale delivery"):
        run(start(Migrations(), object()))


def test_start_does_not_load_the_testing_package() -> None:
    """A fresh process that calls start does not import kazsocial.testing."""
    script = (
        "import sys\n"
        "from kazsocial import start\n"
        "async def go():\n"
        "    class Migrations:\n"
        "        async def verify(self):\n"
        "            return []\n"
        "        async def apply(self, *, target=None, dry_run=False):\n"
        "            return []\n"
        "    try:\n"
        "        await start(Migrations(), object())\n"
        "    except Exception:\n"
        "        pass\n"
        "import asyncio\n"
        "asyncio.run(go())\n"
        "bad = [n for n in sys.modules if n == 'kazsocial.testing' or n.startswith('kazsocial.testing.')]\n"
        "raise SystemExit(0 if not bad else 1)\n"
    )
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def _outside(folder: Path) -> SimpleNamespace:
    """An entry-point module with one floor and one held id. No migrations."""
    folder.mkdir()
    (folder / "__init__.py").write_text('"""Outside."""\n', encoding="utf-8")
    (folder / "module.toml").write_text(
        'id = "outside"\nversion = "0.1.0"\ntitle_en = "Outside"\ntitle_ar = "خارج"\n'
        'layer = 2\nkernel = ">=0.1,<1"\nrequires = ["storage"]\n',
        encoding="utf-8",
    )
    (folder / "kinds.py").write_text(
        '"""Kinds."""\n'
        "from kazsocial.kernel.i18n import Bilingual as B\n"
        "from kazsocial.kernel.registry import Declaration\n"
        'FLOORS = (Declaration("outside.floor.keep", B("Keep", "أبق")),)\n'
        'HELD = (Declaration("outside.held.wait", B("Wait", "انتظر")),)\n',
        encoding="utf-8",
    )
    return SimpleNamespace(name="outside", value="outside_locks")


def _conninfo(host: str, port: str, database: str, user: str, password: str) -> str:
    return f"host={host} port={port} dbname={database} user={user} password={password}"


def _as_role(dsn: str, user: str, password: str) -> str:
    """*dsn* with its user and password replaced. The other fields stay."""
    kept = [part for part in dsn.split() if not part.startswith(("user=", "password="))]
    return " ".join([*kept, f"user={user}", f"password={password}"])


async def _wait_and_create(admin: str) -> str:
    """The conninfo of the test database, once Postgres answers."""
    import psycopg

    from test_schema_postgres import require_test_database

    for _ in range(60):
        try:
            conn = await psycopg.AsyncConnection.connect(admin, connect_timeout=2, autocommit=True)
        except Exception:
            await asyncio.sleep(1)
            continue
        try:
            current = str((await (await conn.execute("select current_database()")).fetchone())[0])
            if "test" in current.lower():
                require_test_database(current)
                return admin
            exists = await conn.execute("select 1 from pg_database where datname = %s", ("kazsocial_test",))
            if await exists.fetchone() is None:
                await conn.execute("create database kazsocial_test")
        finally:
            await conn.close()
        opened = admin.replace("dbname=postgres", "dbname=kazsocial_test")
        conn = await psycopg.AsyncConnection.connect(opened, connect_timeout=5)
        try:
            found = str((await (await conn.execute("select current_database()")).fetchone())[0])
            require_test_database(found)
            return opened
        finally:
            await conn.close()
    raise AssertionError("the database did not become ready")


def _listen() -> SimpleNamespace:
    """The driver target: KAZSOCIAL_TEST_DATABASE, or a new pg18 container on 127.0.0.1."""
    named = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    if named:
        return SimpleNamespace(admin=named, database=named, container=None, owned=False)
    password = "kazsocial-test-password"
    # A name of its own for each start: Docker may still be removing the last one.
    name = f"{_CONTAINER}-{uuid.uuid4().hex[:6]}"
    proc = subprocess.run(
        [
            "docker", "run", "-d", "--name", name, "--rm",
            "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={password}",
            "pgvector/pgvector:pg18",
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or proc.stdout)[-500:])
    mapped = subprocess.run(
        ["docker", "port", name, "5432"], capture_output=True, text=True, check=False,
    )
    binding = mapped.stdout.strip().splitlines()[0]
    if not binding.startswith("127.0.0.1:"):
        raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
    port = binding.rsplit(":", 1)[1]
    admin = _conninfo("127.0.0.1", port, "postgres", "postgres", password)
    database = _conninfo("127.0.0.1", port, "kazsocial_test", "postgres", password)
    return SimpleNamespace(admin=admin, database=database, container=name, owned=True)


@pytest.fixture(scope="module")
def ready():
    """A fresh database whose start included one entry-point module."""
    from kazsocial import start
    from kazsocial.kernel import loader
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase

    target = _listen()
    database = run(_wait_and_create(target.admin))
    vault = MemoryVault({_MIGRATION_REF: database})
    hold = tempfile.TemporaryDirectory()
    root = Path(hold.name)
    sys.path.insert(0, str(root))
    endpoint = _outside(root / "outside_locks")
    real = loader.find_modules

    def with_entry(root_path=loader.MODULES_ROOT, package=loader.MODULES_PACKAGE, eps=None):
        return real(root_path, package, [endpoint] if eps is None else eps)

    loader.find_modules = with_entry
    migrator = PostgresMigrator({"dsn_ref": _MIGRATION_REF, "secrets": vault})
    try:
        started = run(start(migrator, migrator))
        app_password = "app-password-not-in-config"
        exists = run(migrator.fetch_text(
            "select 1 from pg_roles where rolname = 'kazsocial_app'"
        ))
        role = (
            f"alter role kazsocial_app password '{app_password}' nosuperuser nobypassrls"
            if exists == "1"
            else f"create role kazsocial_app login password '{app_password}' nosuperuser nobypassrls"
        )
        run(migrator.execute(role))
        run(migrator.execute("grant usage on schema public to kazsocial_app"))
        run(migrator.execute(
            "grant select, insert, update, delete on all tables in schema public to kazsocial_app"
        ))
        vault._values[_APP_REF] = _as_role(database, "kazsocial_app", app_password)
        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        yield SimpleNamespace(
            migrator=migrator, started=started, app=app, password="kazsocial-test-password",
            app_password=app_password,
        )
    finally:
        loader.find_modules = real
        if str(root) in sys.path:
            sys.path.remove(str(root))
        sys.modules.pop("outside_locks", None)
        sys.modules.pop("outside_locks.kinds", None)
        hold.cleanup()
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def test_start_installs_the_rules_and_an_entry_point(ready: SimpleNamespace) -> None:
    """The install row matches the registries, and the entry point's floor is stored."""
    migrator = ready.migrator
    started = ready.started
    assert any(module.id == "outside" for module in started.modules)
    assert started.applied
    assert migrator.config["dsn_ref"].startswith("secret://")
    assert ready.password not in repr(migrator.config)
    assert ready.app_password not in repr(ready.app.config)
    state = run(migrator.fetch_text(
        "select case "
        "when (select count(*) from profile_rule_installs) <> 1 then 'missing' "
        "when (select digest from profile_rule_installs) is distinct from kazsocial_rules_digest() "
        "then 'stale' else 'ok' end"
    ))
    assert state == "ok"
    floor = run(migrator.fetch_text(
        "select kind from profile_locks where entry_id = 'outside.floor.keep'"
    ))
    assert floor == "floor"
    held = run(migrator.fetch_text(
        "select kind from profile_locks where entry_id = 'outside.held.wait'"
    ))
    assert held == "held"
    builtin = run(migrator.fetch_text(
        "select 1 from profile_locks where entry_id = 'x.floor.engaged_first'"
    ))
    assert builtin == "1"


def test_a_stale_migration_refuses_to_serve(ready: SimpleNamespace) -> None:
    """A checksum that no longer matches the file refuses the start. Nothing is reinstalled."""
    from kazsocial import start
    from kazsocial.modules.profiles.services.profiles import StartRefused

    migrator = ready.migrator
    before = run(migrator.fetch_text("select count(*) from schema_migrations"))
    checksum = run(migrator.fetch_text(
        "select checksum from schema_migrations where source = 'storage' and version = '0001'"
    ))
    stale = "0" * 64
    run(migrator.execute(
        "update schema_migrations set checksum = '" + stale + "' "
        "where source = 'storage' and version = '0001'"
    ))
    try:
        with pytest.raises(StartRefused, match="لن يعمل") as caught:
            run(start(migrator, migrator))
        assert "لن يرحّل" in str(caught.value.__cause__)
        after = run(migrator.fetch_text("select count(*) from schema_migrations"))
        assert after == before
    finally:
        run(migrator.execute(
            "update schema_migrations set checksum = '" + checksum + "' "
            "where source = 'storage' and version = '0001'"
        ))


def test_a_stale_install_refuses(ready: SimpleNamespace) -> None:
    """A digest or a module list that does not match refuses, and the database refuses too."""
    from kazsocial.modules.profiles.ports import ProfileRefused
    from kazsocial.modules.profiles.services.profiles import install_rules_at_start, refuse_unless_current

    migrator = ready.migrator
    run(migrator.execute(
        "begin;\n"
        "set local session_replication_role = replica;\n"
        "update profile_rule_installs set digest = 'stale';\n"
        "commit;"
    ))
    try:
        with pytest.raises(ProfileRefused, match="بائدة") as caught:
            run(refuse_unless_current(migrator))
        assert "stale" in str(caught.value)
        with pytest.raises(Exception, match="لا تطابق"):
            run(migrator.execute(
                "select kazsocial_option_enabled("
                "'00000000-0000-7000-8000-000000000099', 'x.floor.engaged_first')"
            ))
    finally:
        run(install_rules_at_start(migrator))


def test_a_failed_install_refuses_and_leaves_the_rules_missing(ready: SimpleNamespace) -> None:
    """A statement that fails does not serve, and a missing row still refuses a write."""
    from kazsocial import start
    from kazsocial.modules.profiles.services.profiles import StartRefused
    from kazsocial.modules.profiles.services.profiles import install_rules_at_start

    migrator = ready.migrator
    source = Path(
        "src/kazsocial/modules/profiles/migrations/0009_module_catalog.sql",
    ).read_text(encoding="utf-8")
    begin = source.index("create function kazsocial_install_rules")
    end = source.index("create function kazsocial_addition_catalog_problem")
    restore = "create or replace function " + source[begin + len("create function "):end]
    run(migrator.execute(
        "create or replace function kazsocial_install_rules("
        "p_locks jsonb, p_requires jsonb, p_bounds jsonb, p_public jsonb, "
        "p_modules jsonb, p_catalog jsonb) "
        "returns void language plpgsql as $$ begin "
        "raise exception 'install failed on purpose'; end; $$;"
    ))
    run(migrator.execute(
        "begin;\n"
        "set local session_replication_role = replica;\n"
        "delete from profile_rule_installs;\n"
        "commit;"
    ))
    try:
        with pytest.raises(StartRefused, match="were not installed") as caught:
            run(start(migrator, migrator))
        assert "install failed on purpose" in str(caught.value.__cause__)
        with pytest.raises(Exception, match="غير مثبتة"):
            run(migrator.execute(
                "select kazsocial_option_enabled("
                "'00000000-0000-7000-8000-000000000099', 'x.floor.engaged_first')"
            ))
    finally:
        run(migrator.execute(restore))
        run(install_rules_at_start(migrator))


def test_a_non_superuser_sees_only_its_organisation(ready: SimpleNamespace) -> None:
    """The application role has no bypass, and row security hides the other organisation."""
    from uuid import UUID, uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId

    migrator = ready.migrator
    role = run(migrator.fetch_text(
        "select case when rolsuper or rolbypassrls then 'bad' else 'ok' end "
        "from pg_roles where rolname = 'kazsocial_app'"
    ))
    assert role == "ok"
    tenant_a = "00000000-0000-7000-8000-0000000000a1"
    tenant_b = "00000000-0000-7000-8000-0000000000a2"
    run(migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{tenant_a}', 'alphaone', 'Alpha', 'ألفا'), "
        f"('{tenant_b}', 'betaone', 'Beta', 'بيتا') "
        "on conflict (id) do nothing"
    ))
    run(migrator.execute(
        "insert into media_objects (id, tenant_id, store, object_key, content_type, size_bytes) values "
        f"('00000000-0000-7000-8000-0000000000b1', '{tenant_a}', 'local', 'a-key', 'text/plain', 1), "
        f"('00000000-0000-7000-8000-0000000000b2', '{tenant_b}', 'local', 'b-key', 'text/plain', 1) "
        "on conflict (id) do nothing"
    ))

    async def seen(session):
        return await session.fetch_value("select count(*) from media_objects")

    ctx_a = Context(
        tenant_id=TenantId(UUID(tenant_a)), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="a",
    )
    assert run(ready.app.transaction(ctx_a, seen)) == 1

    async def sneak(session):
        await session.execute(
            "insert into media_objects (id, tenant_id, store, object_key, content_type, size_bytes) "
            "values (%s, %s, 'local', 'sneak', 'text/plain', 1)",
            (str(uuid4()), tenant_b),
        )

    with pytest.raises(Exception):
        run(ready.app.transaction(ctx_a, sneak))
    hidden = run(migrator.fetch_text(
        "select count(*)::text from media_objects where object_key = 'sneak'"
    ))
    assert hidden == "0"


def test_a_failing_migration_records_nothing_and_frees_the_lock(
    ready: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """The failed file is rolled back, schema_migrations is unchanged, and the lock is free."""
    import hashlib

    from kazsocial import start
    from kazsocial.modules.profiles.services.profiles import StartRefused
    from kazsocial.modules.storage.services import migrations as migration_mod

    bad = tmp_path / "9999_boom.sql"
    bad.write_text("select 1/0;\n", encoding="utf-8")
    real = migration_mod.discover

    def with_bad(directory=migration_mod.MIGRATIONS_DIR, modules=None):
        files = list(real(directory, modules))
        digest = hashlib.sha256(bad.read_bytes()).hexdigest()
        files.append(migration_mod.MigrationFile("9999", "boom", bad, digest, "storage"))
        return files

    monkeypatch.setattr(migration_mod, "discover", with_bad)
    before = run(ready.migrator.fetch_text("select count(*)::text from schema_migrations"))
    with pytest.raises(StartRefused, match="will not serve") as caught:
        run(start(ready.migrator, ready.migrator))
    assert "9999" in str(caught.value.__cause__)
    after = run(ready.migrator.fetch_text("select count(*)::text from schema_migrations"))
    assert after == before
    recorded = run(ready.migrator.fetch_text(
        "select count(*)::text from schema_migrations where version = '9999'"
    ))
    assert recorded == "0"
    assert run(ready.migrator.lock_holder()) is None
