"""The LINE example (``examples/line``), built from the guide, on the present contracts.

The module is not installed into the environment. A ``dist-info`` written to a
temporary folder gives its ``kazsocial.modules`` entry point to the subprocesses
that need it, so no other test sees it. The whole path runs in one of them,
on a new database.

Needs a Postgres with pgvector. Set KAZSOCIAL_TEST_DATABASE to use a server, or
the test starts its own container (Docker) and removes it.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

from example_runs import run_all, test_files as _files

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "line"


def _docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, check=False)
    if done.returncode:
        raise AssertionError(done.stderr.decode("utf-8", "replace")[-800:])
    return done.stdout.decode("utf-8", "replace")


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """An environment in which ``line.network`` is an installed module."""
    site = tmp_path_factory.mktemp("line-site")
    info = site / "kazsocial_line_network-0.1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: kazsocial-line-network\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(
        "[kazsocial.modules]\nline.network = kazsocial_line_network\n", encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        item for item in (str(site), str(EXAMPLE), env.get("PYTHONPATH", "")) if item)
    env["PYTHONUTF8"] = "1"
    return env


@pytest.fixture(scope="module")
def owner_dsn():
    """The connection string of the owner of a new, empty database."""
    import psycopg
    from psycopg.conninfo import make_conninfo

    server = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    container = None
    if not server:
        container = f"kazsocial-line-path-{uuid4().hex[:8]}"
        _docker("run", "-d", "--rm", "--name", container, "-p", "127.0.0.1::5432",
                "-e", "POSTGRES_PASSWORD=test", "pgvector/pgvector:pg18")
    try:
        if container:
            port = _docker("port", container, "5432").split()[0].rsplit(":", 1)[1]
            server = f"host=127.0.0.1 port={port} dbname=postgres user=postgres password=test"
        for attempt in range(240):
            try:
                admin = psycopg.connect(server, autocommit=True)
                break
            except psycopg.OperationalError:
                if attempt == 239:
                    raise
                time.sleep(0.5)
        database = f"kazsocial_test_line_{uuid4().hex[:8]}"
        with admin:
            admin.execute(f"create database {database}")
            try:
                yield make_conninfo(server, dbname=database)
            finally:
                admin.execute(f"drop database {database} with (force)")
    finally:
        if container:
            _docker("rm", "-f", container)


def _run(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        [sys.executable, *args], capture_output=True, check=False, timeout=900, cwd=ROOT, env=env,
    )
    out = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
    assert done.returncode == 0, out[-9000:]
    return out


#: The files that need a database of their own. Every other one runs without.
_NEEDS_DATABASE = ("test_runtime.py",)


def _line_tests(database: bool) -> list[Path]:
    found = _files(ROOT / "examples" / "line" / "tests")
    return [path for path in found if (path.name in _NEEDS_DATABASE) is database]


def test_the_adapter_against_its_simulator(installed: dict[str, str]) -> None:
    run_all(_line_tests(False), cwd=ROOT, env=installed, timeout=900)


def test_the_whole_path(installed: dict[str, str], owner_dsn: str) -> None:
    run_all(_line_tests(True), cwd=ROOT, env={**installed, "KAZSOCIAL_LINE_DSN": owner_dsn},
            timeout=900)


def test_the_module_check_passes(installed: dict[str, str]) -> None:
    out = _run(installed, "-m", "kazsocial.testing", "line.network")
    assert "No problems." in out, out[-3000:]
