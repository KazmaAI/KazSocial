"""Backups that prove themselves: database dumps, object copies, restic snapshots and restore drills.

Every run is recorded in ``backup_runs`` (under the platform tenant for install-wide runs). A backup
that has never been restored is not trusted: the restore drill restores the latest backup into a scratch
database on a schedule, checks it, and raises ``restore_drill.failed`` when it does not hold.
Credentials of backup targets are vault references; they never appear on a command line or in a child
process's environment.

No Python here starts a process. ``deploy/backup`` takes the dump, checks it, restores it into an
empty database and runs the drill. What needs the application is the one step after a restore that
SQL cannot do: ``BackupRunner.reapply_forgets``.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired, not_wired
from kazsocial.modules.storage.ports import ObjectStorePort
from kazsocial.modules.security.ports import SecretRef
from kazsocial.modules.storage.ports import DatabasePort

logger = logging.getLogger(__name__)


class BackupKind(StrEnum):
    POSTGRES_DUMP = "postgres_dump"
    OBJECTS = "objects"
    RESTIC_SNAPSHOT = "restic_snapshot"
    RESTORE = "restore"
    RESTORE_DRILL = "restore_drill"
    TENANT_EXPORT = "tenant_export"


@dataclass(frozen=True, slots=True)
class BackupTarget:
    """Where backups go: a restic repository (S3, Azure, GCS, SFTP or a local path)."""

    repository: str
    password: SecretRef
    credentials: SecretRef | None = None
    keep_daily: int = 7
    keep_weekly: int = 4
    keep_monthly: int = 12


@dataclass(frozen=True, slots=True)
class BackupResult:
    run_id: UUID
    kind: BackupKind
    started_at: datetime
    finished_at: datetime
    size_bytes: int
    checksum: str
    snapshot_ref: str = ""


class BackupRunner:
    """Runs backups, restores and drills. Processes run off the event loop with a time bound."""

    def __init__(
        self, db: DatabasePort, objects: ObjectStorePort, target: BackupTarget,
        converge: Callable[[Context], Awaitable[int]] | None = None,
    ) -> None:
        self._db = db
        self._objects = objects
        self._target = target
        #: The memory module's ``ForgetService.converge``.
        self._converge = converge

    async def reapply_forgets(self, ctx: Context) -> int:
        """Apply one organisation's forget ledger to a restored database; how many entries ran.

        The restore keeps the database closed until this returns. A failure is
        raised, so the database stays closed. What a legal hold keeps stays.
        """
        if self._converge is None:
            raise NotWired("deploy.restore")
        return await self._converge(ctx)

    async def dump_postgres(self, ctx: Context) -> BackupResult:
        """``pg_dump --format=custom`` of the whole database, checksummed."""
        not_wired("deploy.backup.postgres")

    async def copy_objects(self, ctx: Context) -> BackupResult:
        """Copy the object store's new and changed objects to the backup target."""
        not_wired("deploy.backup.objects")

    async def restic_snapshot(self, ctx: Context) -> BackupResult:
        """An encrypted, de-duplicated restic snapshot of the dump and the objects, then the forget policy."""
        not_wired("deploy.backup.restic")

    async def restore(self, ctx: Context, snapshot_ref: str, *, target_database: str) -> BackupResult:
        """Restore a snapshot into *target_database*; the forget ledger is replayed after it."""
        not_wired("deploy.restore")

    async def restore_drill(self, ctx: Context) -> BackupResult:
        """Restore the latest snapshot into a scratch database and check it (tables, chain, counts)."""
        not_wired("deploy.restore_drill")
