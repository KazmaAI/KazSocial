"""The hash-chained audit log in Postgres."""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.modules.audit.ports import (
    AuditEntry,
    AuditLogPort,
    AuditQuery,
    AuditRecord,
    AuditSeal,
    ChainReport,
    ExportFormat,
)
from kazsocial.kernel.base import Adapter


class PostgresAuditLog(Adapter, AuditLogPort):
    """Hash-chained audit log in Postgres. Stub: every method raises NotWired.

    audit_log rows appended under a per-tenant advisory lock; row_hash is SHA-256 over the canonical JSON
    of the entry and prev_hash. A trigger refuses update, delete and truncate.
    """

    option_id = "audit.log.postgres"

    async def append(self, ctx: Context, entry: AuditEntry) -> AuditRecord:
        self._not_wired()

    async def query(self, ctx: Context, query: AuditQuery) -> list[AuditRecord]:
        self._not_wired()

    async def head(self, ctx: Context) -> AuditRecord | None:
        self._not_wired()

    async def verify_chain(
        self, ctx: Context, *, from_seq: int | None = None, to_seq: int | None = None
    ) -> ChainReport:
        self._not_wired()

    async def export(self, ctx: Context, query: AuditQuery, fmt: ExportFormat) -> AsyncIterator[bytes]:
        self._not_wired()

    async def seal(self, ctx: Context) -> AuditSeal:
        self._not_wired()
