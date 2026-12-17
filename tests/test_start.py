"""Start: registries, migrations, then the rules. A failed step does not serve.

The database is the disposable Postgres the schema test uses. No network.
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazmax.kernel.errors import ConfigError
from kazmax.modules.storage.adapters.postgres import PostgresMigrator, _up_to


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

    from kazmax.modules.storage.services.migrations import MigrationRunner

    port = Migrations()
    with pytest.raises(ConfigError, match="لن يرحّل"):
        asyncio.run(MigrationRunner(port).upgrade())
    assert port.applied is False


def test_a_broken_registry_refuses_before_migrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Registries are built first. A broken one does not migrate and does not serve."""
    import kazmax.kernel.registry as registry
    import kazmax.modules.profiles.services.profiles as profiles
    from kazmax import start
    from kazmax.modules.profiles.services.profiles import StartRefused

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
        asyncio.run(start(Migrations(), object()))
    assert seen == []
    assert caught.value.__cause__ is not None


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
        "from kazmax.kernel.i18n import Bilingual as B\n"
        "from kazmax.kernel.registry import Declaration\n"
        'FLOORS = (Declaration("outside.floor.keep", B("Keep", "أبق")),)\n'
        'HELD = (Declaration("outside.held.wait", B("Wait", "انتظر")),)\n',
        encoding="utf-8",
    )
    return SimpleNamespace(name="outside", value="outside_locks")


@pytest.fixture(scope="module")
def ready():
    """A fresh database whose start included one entry-point module."""
    from kazmax import start
    from kazmax.kernel import loader
    from test_schema_postgres import _runner, fresh_schema

    command = _runner()
    if command is None:
        pytest.skip("no disposable Postgres: set KAZMAX_TEST_PG_CONTAINER or KAZMAX_TEST_DATABASE")
    hold = tempfile.TemporaryDirectory()
    root = Path(hold.name)
    sys.path.insert(0, str(root))
    endpoint = _outside(root / "outside_locks")
    real = loader.find_modules

    def with_entry(root_path=loader.MODULES_ROOT, package=loader.MODULES_PACKAGE, eps=None):
        return real(root_path, package, [endpoint] if eps is None else eps)

    loader.find_modules = with_entry
    fresh_schema()
    migrator = PostgresMigrator({"psql": command})
    try:
        started = asyncio.run(start(migrator, migrator))
        yield SimpleNamespace(migrator=migrator, started=started, command=command)
    finally:
        loader.find_modules = real
        sys.path.remove(str(root))
        sys.modules.pop("outside_locks", None)
        sys.modules.pop("outside_locks.kinds", None)
        hold.cleanup()


def test_start_installs_the_rules_and_an_entry_point(ready: SimpleNamespace) -> None:
    """The install row matches the registries, and the entry point's floor is stored."""
    migrator = ready.migrator
    started = ready.started
    assert any(module.id == "outside" for module in started.modules)
    assert started.applied
    state = asyncio.run(migrator.fetch_text(
        "select case "
        "when (select count(*) from profile_rule_installs) <> 1 then 'missing' "
        "when (select digest from profile_rule_installs) is distinct from kazmax_rules_digest() "
        "then 'stale' else 'ok' end"
    ))
    assert state == "ok"
    floor = asyncio.run(migrator.fetch_text(
        "select kind from profile_locks where entry_id = 'outside.floor.keep'"
    ))
    assert floor == "floor"
    held = asyncio.run(migrator.fetch_text(
        "select kind from profile_locks where entry_id = 'outside.held.wait'"
    ))
    assert held == "held"
    builtin = asyncio.run(migrator.fetch_text(
        "select 1 from profile_locks where entry_id = 'x.floor.engaged_first'"
    ))
    assert builtin == "1"


def test_a_stale_migration_refuses_to_serve(ready: SimpleNamespace) -> None:
    """A checksum that no longer matches the file refuses the start. Nothing is reinstalled."""
    from kazmax import start
    from kazmax.modules.profiles.services.profiles import StartRefused

    migrator = ready.migrator
    before = asyncio.run(migrator.fetch_text("select count(*) from schema_migrations"))
    checksum = asyncio.run(migrator.fetch_text(
        "select checksum from schema_migrations where source = 'storage' and version = '0001'"
    ))
    stale = "0" * 64
    asyncio.run(migrator.execute(
        "update schema_migrations set checksum = '" + stale + "' "
        "where source = 'storage' and version = '0001'"
    ))
    try:
        with pytest.raises(StartRefused, match="لن يعمل") as caught:
            asyncio.run(start(migrator, migrator))
        assert "لن يرحّل" in str(caught.value.__cause__)
        after = asyncio.run(migrator.fetch_text("select count(*) from schema_migrations"))
        assert after == before
    finally:
        asyncio.run(migrator.execute(
            "update schema_migrations set checksum = '" + checksum + "' "
            "where source = 'storage' and version = '0001'"
        ))


def test_a_stale_install_refuses(ready: SimpleNamespace) -> None:
    """A digest or a module list that does not match refuses, and the database refuses too."""
    from kazmax.modules.profiles.ports import ProfileRefused
    from kazmax.modules.profiles.services.profiles import install_rules_at_start, refuse_unless_current

    migrator = ready.migrator
    asyncio.run(migrator.execute(
        "begin;\n"
        "set local session_replication_role = replica;\n"
        "update profile_rule_installs set digest = 'stale';\n"
        "commit;"
    ))
    try:
        with pytest.raises(ProfileRefused, match="بائدة") as caught:
            asyncio.run(refuse_unless_current(migrator))
        assert "stale" in str(caught.value)
        with pytest.raises(ConfigError, match="لا تطابق"):
            asyncio.run(migrator.execute(
                "select kazmax_option_enabled("
                "'00000000-0000-7000-8000-000000000099', 'x.floor.engaged_first')"
            ))
    finally:
        asyncio.run(install_rules_at_start(migrator))


def test_a_failed_install_refuses_and_leaves_the_rules_missing(ready: SimpleNamespace) -> None:
    """A statement that fails does not serve, and a missing row still refuses a write."""
    from kazmax import start
    from kazmax.modules.profiles.services.profiles import StartRefused
    from kazmax.modules.profiles.services.profiles import install_rules_at_start

    migrator = ready.migrator
    source = Path("src/kazmax/modules/profiles/migrations/0004_rule_install.sql").read_text(encoding="utf-8")
    begin = source.index("create function kazmax_install_rules")
    end = source.index("create or replace function kazmax_option_enabled")
    restore = "create or replace function " + source[begin + len("create function "):end]
    asyncio.run(migrator.execute(
        "create or replace function kazmax_install_rules("
        "p_locks jsonb, p_requires jsonb, p_bounds jsonb, p_public jsonb, p_modules jsonb) "
        "returns void language plpgsql as $$ begin "
        "raise exception 'install failed on purpose'; end; $$;"
    ))
    asyncio.run(migrator.execute(
        "begin;\n"
        "set local session_replication_role = replica;\n"
        "delete from profile_rule_installs;\n"
        "commit;"
    ))
    try:
        with pytest.raises(StartRefused, match="were not installed") as caught:
            asyncio.run(start(migrator, migrator))
        assert "install failed on purpose" in str(caught.value.__cause__)
        with pytest.raises(ConfigError, match="غير مثبتة"):
            asyncio.run(migrator.execute(
                "select kazmax_option_enabled("
                "'00000000-0000-7000-8000-000000000099', 'x.floor.engaged_first')"
            ))
    finally:
        asyncio.run(migrator.execute(restore))
        asyncio.run(install_rules_at_start(migrator))
