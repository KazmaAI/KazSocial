"""Finding and applying the migrations: the legacy ones and every module's own.

:func:`discover` lists every migration file in the one order they run in,
with a SHA-256 of each; it needs no database. Each file has a source: a
module's id, or :data:`LEGACY` for ``kazsocial/db/migrations`` while the code
moves into modules (docs/08-modules.md). A version is unique within its source.

The order keeps every reference pointing at a table that already exists:
modules of layers 1 and 2 first, in dependency order (they hold the tables
everything else references, such as ``tenants``), then the legacy files,
then the modules of layer 3 and above, which may still reference legacy tables.

:class:`MigrationRunner` applies them through a :class:`~kazsocial.modules.storage.ports.MigrationPort`,
forward only, each file in one transaction, under one lock, and refuses to
run when an applied file has changed since it was applied.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.loader import ModuleInfo, dependency_order, find_builtin
from kazsocial.kernel.sql import migration_files
from kazsocial.modules.storage.ports import LEGACY_SOURCE, MigrationPort, MigrationRecord

logger = logging.getLogger(__name__)

#: The source of the legacy migrations.
LEGACY: Final = LEGACY_SOURCE
#: Where the legacy migrations live until every table has moved into a module.
MIGRATIONS_DIR: Final = Path(__file__).resolve().parents[3] / "db" / "migrations"
#: Modules of this layer and below run before the legacy migrations.
BEFORE_LEGACY_UP_TO_LAYER: Final = 2
_NAME = re.compile(r"^(?P<version>\d{4})_(?P<name>[a-z0-9_]+)\.sql$")


@dataclass(frozen=True, slots=True)
class MigrationFile:
    version: str
    name: str
    path: Path
    checksum: str
    source: str = LEGACY

    @property
    def label(self) -> str:
        """``0001_name`` for a legacy file, ``module/0001_name`` for a module's."""
        own = f"{self.version}_{self.name}"
        return own if self.source == LEGACY else f"{self.source}/{own}"

    def record(self) -> MigrationRecord:
        """This file as a record not applied yet."""
        return MigrationRecord(self.version, self.name, self.checksum, source=self.source)


def _files(paths: Sequence[Path], source: str) -> list[MigrationFile]:
    found: list[MigrationFile] = []
    seen: set[str] = set()
    for path in paths:
        match = _NAME.match(path.name)
        if match is None:
            raise ConfigError(f"Migration file name {path.name!r} ({source}) is not NNNN_name.sql.")
        version = match["version"]
        if version in seen:
            raise ConfigError(f"Migration version {version} is used twice ({source}).")
        seen.add(version)
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        found.append(MigrationFile(version, match["name"], path, checksum, source))
    return found


def discover(directory: Path = MIGRATIONS_DIR,
             modules: Sequence[ModuleInfo] | None = None) -> list[MigrationFile]:
    """Every migration file in the order it runs; ``ConfigError`` on a bad name or a repeated version.

    *modules* are the built-in modules unless given.
    """
    ordered = dependency_order(find_builtin() if modules is None else modules)
    early = [m for m in ordered if m.manifest.layer <= BEFORE_LEGACY_UP_TO_LAYER]
    late = [m for m in ordered if m.manifest.layer > BEFORE_LEGACY_UP_TO_LAYER]
    out: list[MigrationFile] = []
    for module in early:
        out.extend(_files(migration_files(module.path), module.id))
    out.extend(_files(sorted(directory.glob("*.sql")), LEGACY))
    for module in late:
        out.extend(_files(migration_files(module.path), module.id))
    return out


def schema_sql(directory: Path = MIGRATIONS_DIR, modules: Sequence[ModuleInfo] | None = None) -> str:
    """Every migration's text, in the order they run: the whole schema, read with no database."""
    return "\n".join(f.path.read_text(encoding="utf-8") for f in discover(directory, modules))


def checksum_problems(files: list[MigrationFile], applied: list[MigrationRecord]) -> list[str]:
    """Applied migrations whose file changed or disappeared."""
    by_key = {(f.source, f.version): f for f in files}
    out: list[str] = []
    for rec in applied:
        current = by_key.get((rec.source, rec.version))
        label = MigrationFile(rec.version, rec.name, Path(), "", rec.source).label
        if current is None:
            out.append(f"{label}: applied, but the file is gone")
        elif current.checksum != rec.checksum:
            out.append(f"{label}: the file changed after it was applied")
    return out


class MigrationRunner:
    """Applies the migrations at start-up (the ``migrate`` process role) and before an upgrade."""

    def __init__(self, migrations: MigrationPort) -> None:
        self._migrations = migrations

    async def upgrade(self, *, target: str | None = None, dry_run: bool = False) -> list[MigrationRecord]:
        """Verify the applied files, then apply what is pending up to *target*.

        A file that changed after it was applied refuses the run. Nothing is
        applied in that case.
        """
        problems = await self._migrations.verify()
        if problems:
            raise ConfigError(
                "A migration changed after it was applied, so KazSocial will not migrate. "
                "تغير ترحيل بعد تطبيقه، ولن يرحّل KazSocial. " + "; ".join(problems)
            )
        return await self._migrations.apply(target=target, dry_run=dry_run)

    async def status(self) -> tuple[list[MigrationRecord], list[MigrationRecord], list[str]]:
        """Applied, pending, and problems."""
        applied = await self._migrations.applied()
        pending = await self._migrations.pending()
        return applied, pending, await self._migrations.verify()
