"""Data subject requests: access, export, erasure, rectification, restriction and objection.

A request is verified first, then reaches every area through its eraser. An erasure is written to the
forget ledger before anything is removed, keeps what a legal hold wins, and ends with a deletion receipt.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import (
    DataSubject,
    DeletionReceipt,
    DsrId,
    DsrKind,
    ErasurePort,
    ErasureReport,
    PrivacyStorePort,
)

logger = logging.getLogger(__name__)


class DataSubjectService:
    """Handles requests from the people whose data KazSocial keeps."""

    def __init__(self, store: PrivacyStorePort, erasers: Sequence[ErasurePort]) -> None:
        self._store = store
        self._erasers = erasers

    async def receive(self, ctx: Context, kind: DsrKind, subject: DataSubject, *, channel: str) -> DsrId:
        """Record a request with its due date; write ``dsr.received``."""
        not_wired("privacy.dsr.receive")

    async def verify_identity(self, ctx: Context, dsr_id: DsrId, *, evidence: str) -> bool:
        """Confirm the requester is the subject (for an X user: a DM from the same X user id)."""
        not_wired("privacy.dsr.verify_identity")

    async def access(self, ctx: Context, dsr_id: DsrId) -> list[ErasureReport]:
        """What is kept about the subject, per area and table."""
        not_wired("privacy.dsr.access")

    async def export(self, ctx: Context, dsr_id: DsrId) -> AsyncIterator[bytes]:
        """Everything kept about the subject, in a portable format."""
        not_wired("privacy.dsr.export")

    async def erase(self, ctx: Context, dsr_id: DsrId) -> DeletionReceipt:
        """Forget the subject everywhere, except what a legal hold keeps; write ``dsr.completed``."""
        not_wired("privacy.dsr.delete")

    async def rectify(self, ctx: Context, dsr_id: DsrId, changes: Mapping[str, object]) -> int:
        """Correct what is kept; the old value stays in the fact's history."""
        not_wired("privacy.dsr.rectify")

    async def restrict(self, ctx: Context, dsr_id: DsrId, *, restricted: bool = True) -> int:
        """Keep the data but stop every other use of it."""
        not_wired("privacy.dsr.restrict")

    async def object_to_processing(self, ctx: Context, dsr_id: DsrId) -> int:
        """Stop processing based on legitimate interests, and stop engaging the person."""
        not_wired("privacy.dsr.object")

    async def due_date(self, ctx: Context, kind: DsrKind, received_at: datetime) -> datetime:
        """When the request must be answered, under the tenant's law profile."""
        not_wired("privacy.dsr.deadlines")
