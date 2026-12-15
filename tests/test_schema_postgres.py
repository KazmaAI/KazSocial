"""The migrations apply, in discover() order, on a real Postgres with pgvector.

The test skips when no disposable database is named. Set
``KAZMAX_TEST_PG_CONTAINER`` to a Postgres container (the ``pgvector`` image)
or ``KAZMAX_TEST_PSQL`` to a ``psql`` command that connects to one. Agents run
this before every commit (docs/09-progress.md).
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from kazmax.modules.storage.services.migrations import discover

_RESET = "drop schema if exists public cascade; create schema public;\n"


def _runner() -> list[str] | None:
    """The command that runs one SQL script on the disposable database, or None."""
    container = os.environ.get("KAZMAX_TEST_PG_CONTAINER")
    if container:
        return ["docker", "exec", "-i", container, "psql", "-v", "ON_ERROR_STOP=1",
                "-U", "postgres", "-d", "kazmax", "-q"]
    psql = os.environ.get("KAZMAX_TEST_PSQL")
    if psql:
        return psql.split()
    if shutil.which("psql") and os.environ.get("KAZMAX_TEST_DATABASE"):
        return ["psql", os.environ["KAZMAX_TEST_DATABASE"], "-v", "ON_ERROR_STOP=1", "-q"]
    return None


def apply_sql(sql: str) -> None:
    """Run *sql* on the disposable database. Skip the test when none is configured."""
    command = _runner()
    if command is None:
        pytest.skip("no disposable Postgres: set KAZMAX_TEST_PG_CONTAINER or KAZMAX_TEST_DATABASE")
    proc = subprocess.run(command, input=sql.encode("utf-8"), capture_output=True)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace")
        out = proc.stdout.decode("utf-8", "replace")
        raise AssertionError((err or out)[-4000:])


def fresh_schema() -> None:
    """An empty public schema on the disposable database."""
    apply_sql(_RESET)


def test_every_migration_applies_in_discover_order() -> None:
    """Every migration file loads, in the order discover() returns."""
    fresh_schema()
    for migration in discover():
        try:
            apply_sql(migration.path.read_text(encoding="utf-8"))
        except AssertionError as exc:
            raise AssertionError(f"{migration.label} failed to apply:\n{exc}") from None
