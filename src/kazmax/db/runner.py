"""Finding and applying the migrations.

:func:`discover` reads ``kazmax/db/migrations/*.sql`` in order with a SHA-256 of each file; it needs
no database. :class:`MigrationRunner` applies them through a :class:`~kazmax.ports.storage.MigrationPort`,
forward only, each file in one transaction, under one lock, and refuses to run when an applied file has
changed since it was applied.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from kazmax.kernel.errors import ConfigError, not_wired
from kazmax.ports.storage import MigrationPort, MigrationRecord

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_NAME = re.compile(r"^(?P<version>\d{4})_(?P<name>[a-z0-9_]+)\.sql$")


@dataclass(frozen=True, slots=True)
class MigrationFile:
    version: str
    name: str
    path: Path
    checksum: str

    def record(self) -> MigrationRecord:
        """This file as a record not applied yet."""
        return MigrationRecord(self.version, self.name, self.checksum)


def discover(directory: Path = MIGRATIONS_DIR) -> list[MigrationFile]:
    """Every migration file in version order; ``ConfigError`` on a bad name or a repeated version."""
    found: list[MigrationFile] = []
    seen: set[str] = set()
    for path in sorted(directory.glob("*.sql")):
        match = _NAME.match(path.name)
        if match is None:
            raise ConfigError(f"Migration file name {path.name!r} is not NNNN_name.sql.")
        version = match["version"]
        if version in seen:
            raise ConfigError(f"Migration version {version} is used twice.")
        seen.add(version)
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        found.append(MigrationFile(version, match["name"], path, checksum))
    return found


def checksum_problems(files: list[MigrationFile], applied: list[MigrationRecord]) -> list[str]:
    """Applied migrations whose file changed or disappeared."""
    by_version = {f.version: f for f in files}
    out: list[str] = []
    for rec in applied:
        current = by_version.get(rec.version)
        if current is None:
            out.append(f"{rec.version}_{rec.name}: applied, but the file is gone")
        elif current.checksum != rec.checksum:
            out.append(f"{rec.version}_{rec.name}: the file changed after it was applied")
    return out


class MigrationRunner:
    """Applies the migrations at start-up (the ``migrate`` process role) and before an upgrade."""

    def __init__(self, migrations: MigrationPort) -> None:
        self._migrations = migrations

    async def upgrade(self, *, target: str | None = None, dry_run: bool = False) -> list[MigrationRecord]:
        """Verify the applied files, then apply what is pending up to *target*."""
        not_wired("storage.migrations.runner")

    async def status(self) -> tuple[list[MigrationRecord], list[MigrationRecord], list[str]]:
        """Applied, pending, and problems."""
        not_wired("storage.migrations.runner")
