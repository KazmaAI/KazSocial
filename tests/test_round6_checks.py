"""Round 6: the module check, the database roles, the test runner and the starters."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import subprocess
import sys
import time
from abc import abstractmethod
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.base import Adapter, Port
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.options import Area, Option, Status
from kazsocial.options import gates as option_gates

ROOT = Path(__file__).resolve().parents[1]


def run(work):
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        return runner.run(work)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- finding 1: one SDK, one owner ----------------------------------------------

def _two_owners():
    """The shipped modules, with a second module claiming X's SDK."""
    modules = find_builtin()
    changed = tuple(
        replace(item, manifest=replace(item.manifest, sdk_homes=(*item.manifest.sdk_homes, "xdk")))
        if item.id == "storage" else item
        for item in modules
    )
    owners = tuple(item for item in changed if item.id in ("storage", "networks.x"))
    assert len(owners) == 2
    return changed, owners


def _shared_codes(found):
    return [item for item in found if getattr(item, "code", "") == "sdk_has_two_owners"]


def test_every_owner_of_an_sdk_is_told_by_the_module_check() -> None:
    from kazsocial.kernel import gates
    from kazsocial.testing.support import shared_problems

    modules, owners = _two_owners()
    for owner in owners:
        found = _shared_codes(shared_problems(owner, modules))
        mine = [item for item in found if item.startswith(f"{owner.package}:")]
        assert mine, found
        assert "xdk" in mine[0] and "networks.x" in mine[0] and "storage" in mine[0]
        assert mine[0].ar and mine[0].ar != str(mine[0])
        assert len(found) == len(set(found))
    assert _shared_codes(gates.readiness_problems(modules))
    assert not _shared_codes(gates.readiness_problems(find_builtin()))


def test_start_refuses_an_sdk_with_two_owners(monkeypatch) -> None:
    from kazsocial import start
    from kazsocial.kernel import loader
    from kazsocial.modules.profiles.services.profiles import StartRefused

    modules, _owners = _two_owners()
    monkeypatch.setattr(loader, "find_modules", lambda *a, **k: modules)
    with pytest.raises(StartRefused) as refused:
        run(start(None, None))
    said = str(refused.value)
    assert "SDK" in said and "حزمة" in said
    assert "xdk" in str(refused.value.__cause__)


# -- finding 2: a stand-in's requests are seen ----------------------------------

class _Answer:
    status = 200
    headers: dict[str, str] = {}
    body = b"{}"


class _Slotted:
    """A stand-in that takes no new attribute."""

    __slots__ = ("sent",)

    def __init__(self) -> None:
        self.sent: list[object] = []

    async def request(self, ctx, request):
        self.sent.append(request)
        return _Answer()


class _Silent:
    """A stand-in that drops an assignment without a word."""

    async def request(self, ctx, request):
        return _Answer()

    def __setattr__(self, name, value):
        del name, value


class _Helper:
    """A stand-in that sends through a method the check cannot see into."""

    __slots__ = ()

    async def request(self, ctx, request):
        return _Answer()

    async def post(self, ctx):
        return await self.request(ctx, object())


class _SamplePort(Port):
    @abstractmethod
    async def publish(self, ctx):
        """An outward call."""


def _sample(stand_in, send):
    class Sample(Adapter, _SamplePort):
        option_id = "core.sample"

        @classmethod
        def for_check(cls):
            return {"http": stand_in()}

        async def publish(self, ctx):
            await send(self.config["http"], ctx)
            self._not_wired()

    words = Bilingual("Sample", "عينة")
    option = Option("core.sample", Area.CORE, words, f"py:{__name__}:Sample", Status.STUB)
    return option_gates.stub_problems([Sample], {"core.sample": option})


async def _plain_send(http, ctx) -> None:
    await http.request(ctx, object())


@pytest.mark.parametrize("stand_in", [_Slotted, _Silent])
def test_a_request_through_a_closed_stand_in_is_counted(stand_in) -> None:
    found = _sample(stand_in, _plain_send)
    assert any("sent before raising NotWired" in item for item in found), found


def test_a_stand_in_whose_requests_cannot_be_seen_is_not_certified() -> None:
    async def send(http, ctx) -> None:
        await http.post(ctx)

    found = _sample(_Helper, send)
    blind = [item for item in found if getattr(item, "code", "") == "stand_in_unobserved"]
    assert blind, found
    assert blind[0].ar and blind[0].ar != str(blind[0])


def test_a_stand_in_without_request_is_not_certified() -> None:
    class Mute:
        async def post(self, ctx):
            return _Answer()

    async def send(http, ctx) -> None:
        del http, ctx

    found = _sample(Mute, send)
    assert any(getattr(item, "code", "") == "stand_in_unobserved" for item in found), found


def test_the_runtime_drive_counts_a_closed_stand_in() -> None:
    from kazsocial.testing import binding

    calls = binding.CallLog()
    config = binding._config(calls)
    stand_in = _Slotted()
    binding._take_double(config, "http", stand_in, calls)
    sent = object()
    run(config["http"].request(None, sent))
    assert list(calls) == [sent]
    assert stand_in.sent == [sent]


# -- finding 7: the database roles ----------------------------------------------

def test_the_init_script_grants_the_application_no_tables() -> None:
    script = (ROOT / "deploy" / "postgres" / "init" / "01-roles.sh").read_text(encoding="utf-8")
    code = "\n".join(line for line in script.splitlines() if not line.startswith("#"))
    assert "default privileges" not in code
    assert "createrole" in code


def _docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr[-800:]
    return done.stdout


@pytest.fixture(scope="module")
def installed_server(tmp_path_factory: pytest.TempPathFactory):
    """A new pgvector cluster set up by the shipped init script, as compose does."""
    import psycopg

    folder = tmp_path_factory.mktemp("secrets")
    folder.chmod(0o755)
    for name in ("owner", "app", "dispatcher"):
        path = folder / f"kazsocial_{name}_db_password"
        path.write_text(f"made-up-{name}\n", encoding="utf-8")
        path.chmod(0o644)
    box = f"kazsocial-roles-{uuid4().hex[:8]}"
    _docker(
        "run", "-d", "--rm", "--name", box, "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_PASSWORD=test", "-e", "POSTGRES_DB=kazsocial_test",
        "-v", f"{ROOT / 'deploy' / 'postgres' / 'init'}:/docker-entrypoint-initdb.d:ro",
        "-v", f"{folder}:/run/secrets:ro", "pgvector/pgvector:pg18",
    )
    try:
        port = _docker("port", box, "5432").split()[0].rsplit(":", 1)[1]
        admin = f"host=127.0.0.1 port={port} dbname=kazsocial_test user=postgres password=test"
        for attempt in range(480):
            try:
                psycopg.connect(admin, connect_timeout=2).close()
                break
            except psycopg.OperationalError:
                if attempt == 479:
                    raise
                time.sleep(0.5)
        yield port, admin, folder
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", box], capture_output=True, check=False)


def _migrate(port: str, folder: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "migrate_database.py"),
         "--host", "127.0.0.1", "--port", port, "--dbname", "kazsocial_test",
         "--owner-password-file", str(folder / "kazsocial_owner_db_password"),
         "--app-password-file", str(folder / "kazsocial_app_db_password")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=ROOT, check=False, timeout=600,
    )


def _app_rights(admin: str) -> None:
    import psycopg

    with psycopg.connect(admin, autocommit=True) as conn:
        def one(sql: str):
            return conn.execute(sql).fetchone()[0]

        for table in ("users", "user_identities", "user_credentials", "user_sessions"):
            assert one("select has_table_privilege('kazsocial_app', "
                       f"'{table}', 'select, insert, update, delete')") is False, table
        assert one("select has_table_privilege('kazsocial_app', 'schema_migrations', "
                   "'insert, update, delete')") is False
        assert one("select has_table_privilege('kazsocial_app', 'workspaces', 'insert')") is True
        assert one("select count(*) from pg_default_acl") == 0
    with psycopg.connect(admin.replace("user=postgres password=test",
                                       "user=kazsocial_app password=made-up-app")) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select 1 from users")


def test_a_new_installation_and_an_old_one_end_with_the_supported_rights(installed_server) -> None:
    import psycopg

    port, admin, folder = installed_server
    done = _migrate(port, folder)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    _app_rights(admin)

    # An installation made by the earlier init script: the role made by the
    # superuser, the owner without CREATEROLE, and the default grants.
    old = (
        "alter role kazsocial_owner nocreaterole",
        "revoke kazsocial_app from kazsocial_owner",
        "alter default privileges for role kazsocial_owner in schema public "
        "grant select, insert, update, delete on tables to kazsocial_app",
        "alter default privileges for role kazsocial_owner in schema public "
        "grant usage, select on sequences to kazsocial_app",
        "alter default privileges for role kazsocial_owner in schema public "
        "grant execute on functions to kazsocial_app",
        "grant select, insert, update, delete on users to kazsocial_app",
    )
    with psycopg.connect(admin, autocommit=True) as conn:
        for statement in old:
            conn.execute(statement)
    refused = _migrate(port, folder)
    assert refused.returncode != 0

    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            (ROOT / "deploy" / "postgres" / "upgrade-roles.sql").read_text(encoding="utf-8"))
    done = _migrate(port, folder)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    _app_rights(admin)


# -- finding 19: the runner sees every test it should ---------------------------

def test_the_runner_ignores_selection_from_the_environment(monkeypatch) -> None:
    runner = _load("round6_run_tests", ROOT / "scripts" / "run_tests.py")
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k test_round6_checks")
    ids = runner.collect()
    assert any(item.startswith("tests/test_gates.py::") for item in ids)


def _example(root: Path, name: str, **files: str) -> None:
    folder = root / "examples" / name / "tests"
    folder.mkdir(parents=True)
    for file, text in files.items():
        (folder / f"{file}.py").write_text(text, encoding="utf-8")


_PASSES = "def test_passes():\n    pass\n"
_SKIPS = "import pytest\ndef test_skips():\n    pytest.skip('no tool')\n"
_DROPS = (
    "def pytest_collection_modifyitems(items):\n"
    "    items[:] = [item for item in items if item.name != 'test_dropped']\n"
)


@pytest.mark.parametrize("files", [
    {"test_module": _PASSES + _SKIPS},
    {"test_module": _PASSES + "def test_dropped():\n    pass\n", "conftest": _DROPS},
    {"test_module": _PASSES, "test_other": "import pytest\npytest.skip('x', allow_module_level=True)\n"},
], ids=["skipped", "deselected", "a-file-skipped"])
def test_an_example_test_that_did_not_run_fails(files, tmp_path, monkeypatch) -> None:
    import test_example_modules as wrapper

    _example(tmp_path, "made", **files)
    monkeypatch.setattr(wrapper, "ROOT", tmp_path)
    with pytest.raises(AssertionError):
        wrapper.test_the_examples_own_tests_pass("made", tmp_path)


def test_an_example_that_passes_whole_is_accepted(tmp_path, monkeypatch) -> None:
    import test_example_modules as wrapper

    _example(tmp_path, "made", test_module=_PASSES + (
        "import pytest\n@pytest.mark.parametrize('n', [1, 2])\ndef test_n(n):\n    pass\n"
        "class TestGroup:\n    def test_inside(self):\n        pass\n"))
    monkeypatch.setattr(wrapper, "ROOT", tmp_path)
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k nothing_at_all")
    wrapper.test_the_examples_own_tests_pass("made", tmp_path)


def test_every_line_test_file_is_run(tmp_path, monkeypatch) -> None:
    import test_line_example as wrapper

    _example(tmp_path, "line", test_module=_PASSES, test_runtime=_PASSES, test_later=_PASSES)
    ran: list[str] = []
    real = subprocess.run

    def record(command, **kwargs):
        ran.extend(str(item) for item in command)
        return real(command, **kwargs)

    monkeypatch.setattr(wrapper, "ROOT", tmp_path)
    monkeypatch.setattr(subprocess, "run", record)
    env = dict(os.environ)
    wrapper.test_the_adapter_against_its_simulator(env)
    wrapper.test_the_whole_path(env, "unused")
    for name in ("test_module.py", "test_runtime.py", "test_later.py"):
        assert any(item.endswith(name) for item in ran), name


# -- finding 20: a copy never takes another package's name ------------------------

def _new_module(tmp_path: Path, site: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(site) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), *args,
         "--title-ar", "نهر", "--into", str(tmp_path / "copy")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, check=False, timeout=300,
    )


@pytest.mark.parametrize("kind", ["distribution", "package"])
def test_a_name_that_is_installed_is_refused(kind, tmp_path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    if kind == "distribution":
        info = site / "kazsocial_river_channel-0.1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            "Metadata-Version: 2.1\nName: KazSocial_River.Channel\nVersion: 0.1.0\n",
            encoding="utf-8")
    else:
        package = site / "kazsocial_river_channel"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
    done = _new_module(tmp_path, site, "channel", "river", "--prefix", "tributary.")
    assert done.returncode == 2, done.stdout + done.stderr
    assert "kazsocial" in done.stderr and "الحزمة" in done.stderr
    assert not (tmp_path / "copy").exists()


# -- finding 22: both date forms count -------------------------------------------

class _Notice:
    source = "https://example.invalid/terms"

    def __init__(self, en: str, ar: str) -> None:
        self.text = Bilingual(en, ar)


@pytest.mark.parametrize("day", ["2026-01-05", "2026-10-09", "05 January 2026", "5 January 2026"])
def test_a_zero_padded_date_counts_in_both_languages(day: str) -> None:
    from kazsocial.kernel.registry import terms_notice_ready

    arabic = day.replace("January", "يناير")
    assert terms_notice_ready((_Notice(f"Read on {day}.", f"قرئت في {arabic}."),))


@pytest.mark.parametrize("day", ["2026-01", "January 2026", "2026-00-00", "2026-02-00"])
def test_a_month_alone_is_no_date(day: str) -> None:
    from kazsocial.kernel.registry import terms_notice_ready

    assert not terms_notice_ready((_Notice(f"Read in {day} by us.", f"قرئت في {day} عندنا."),))
