"""The audit log: who drafted, approved, published, edited or deleted what, and when.

Entries are masked by key and by value before they are written, chained by hash per tenant, and never
changed. The chain is verified on a schedule and sealed (a signed checkpoint kept outside the database),
and a broken chain raises ``audit.chain_broken``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.audit.ports import (
    AuditEntry,
    AuditLogPort,
    AuditQuery,
    AuditRecord,
    AuditSeal,
    ChainReport,
    SiemForwarderPort,
)
from kazsocial.modules.events.ports import DomainEvent

logger = logging.getLogger(__name__)


class AuditService:
    """Records, searches, verifies, seals, exports and forwards the audit log."""

    def __init__(self, log: AuditLogPort, forwarders: Sequence[SiemForwarderPort] = ()) -> None:
        self._log = log
        self._forwarders = forwarders

    async def record(self, ctx: Context, entry: AuditEntry) -> AuditRecord:
        """Append one masked entry at the head of the tenant's chain."""
        not_wired("audit.record")

    async def record_event(self, ctx: Context, event: DomainEvent) -> AuditRecord | None:
        """The audit entry for a domain event, when its type is audited."""
        not_wired("audit.from_events")

    async def search(self, ctx: Context, query: AuditQuery) -> list[AuditRecord]:
        """Entries matching *query*, for auditors."""
        not_wired("audit.search")

    async def verify_chain(self, ctx: Context) -> ChainReport:
        """Recompute the chain; report and alert on the first break."""
        not_wired("audit.hash_chain")

    async def seal(self, ctx: Context) -> AuditSeal:
        """Sign the head of the chain with the audit-seal key."""
        not_wired("audit.seal")

    async def export_csv(self, ctx: Context, query: AuditQuery) -> AsyncIterator[bytes]:
        """The entries as CSV, with their hashes; the export itself is audited."""
        not_wired("audit.export.csv")

    async def export_json(
        self, ctx: Context, query: AuditQuery, *, lines: bool = True
    ) -> AsyncIterator[bytes]:
        """The entries as JSON lines (or one JSON array), with their hashes."""
        not_wired("audit.export.json")

    async def forward(self, ctx: Context) -> int:
        """Send new entries to each SIEM destination from its cursor; return how many were sent."""
        not_wired("audit.siem.forward")
