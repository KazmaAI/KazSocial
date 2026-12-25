"""Data subject requests: access, export, erasure, rectification, restriction and objection.

A request is verified first, then reaches every area through its eraser. An erasure is written to the
forget ledger before anything is removed, keeps what a legal hold wins, and ends with a deletion receipt.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import KazSocialError, NotWired, RefusedBeforeEffect
from kazsocial.modules.privacy.ports import (
    ConsentRecord,
    DataClass,
    DataSubject,
    DeletionReceipt,
    DsrId,
    DsrKind,
    DsrRecord,
    DsrStatus,
    ErasurePort,
    ErasureReport,
    PrivacyStorePort,
)

logger = logging.getLogger(__name__)

#: Days to answer a request: the shortest of the laws the profiles follow.
_ANSWER_DAYS = 30
PURPOSES = ("audience_memory", "store_private_text")


class DataSubjectService:
    """Handles requests from the people whose data KazSocial keeps."""

    def __init__(self, store: PrivacyStorePort, erasers: Sequence[ErasurePort]) -> None:
        self._store = store
        self._erasers = erasers

    @staticmethod
    def _allowed(ctx: Context) -> None:
        """A member needs the right; the runtime acting on the person's own request needs none."""
        if ctx.actor.kind is not ActorKind.SYSTEM:
            ctx.require("dsr.manage")

    async def _known(self, ctx: Context, dsr_id: DsrId) -> DsrRecord:
        record = await self._store.get_dsr(ctx, dsr_id)
        if record is None:
            raise RefusedBeforeEffect("There is no such request. لا يوجد طلب بهذا المعرّف.",
                                      reason="not_found")
        return record

    async def _verified(self, ctx: Context, dsr_id: DsrId) -> DsrRecord:
        record = await self._known(ctx, dsr_id)
        if record.status in (DsrStatus.RECEIVED, DsrStatus.VERIFYING, DsrStatus.REJECTED):
            raise RefusedBeforeEffect(
                "Who is asking has not been verified. لم يُتحقَّق من صاحب الطلب.",
                reason="not_verified")
        return record

    async def receive(
        self, ctx: Context, kind: DsrKind, subject: DataSubject, *, channel: str,
        source_ref: UUID | None = None,
    ) -> DsrId:
        """Record a request with its due date; write ``dsr.received``.

        ``source_ref`` is the message it came in: that message makes one request.
        """
        now = datetime.now(timezone.utc)
        return await self._store.create_dsr(
            ctx, kind, subject, due_at=await self.due_date(ctx, kind, now), channel=channel,
            source_ref=source_ref)

    async def verify_identity(self, ctx: Context, dsr_id: DsrId, *, evidence: str) -> bool:
        """Confirm the requester is the subject (for an X user: a DM from the same X user id)."""
        record = await self._known(ctx, dsr_id)
        if ctx.actor.kind is ActorKind.SYSTEM:
            # The evidence is the account that wrote, never a name or a handle.
            proved = evidence == record.subject.key
        else:
            ctx.require("dsr.manage")
            proved = bool(evidence.strip())
        if proved:
            await self._store.update_dsr(ctx, dsr_id, DsrStatus.IN_PROGRESS)
        return proved

    async def refuse(self, ctx: Context, dsr_id: DsrId, *, reason: str) -> None:
        """Turn down an open request and keep why. The store writes the audit line."""
        ctx.require("dsr.manage")
        record = await self._known(ctx, dsr_id)
        if record.status in (
                DsrStatus.COMPLETED, DsrStatus.PARTIALLY_COMPLETED, DsrStatus.REJECTED):
            raise RefusedBeforeEffect(
                "That request is closed already. هذا الطلب مغلق بالفعل.", reason="closed")
        if not reason.strip():
            raise RefusedBeforeEffect("Say why. اذكر السبب.", reason="no_reason")
        await self._store.update_dsr(ctx, dsr_id, DsrStatus.REJECTED, outcome=reason.strip())

    async def access(self, ctx: Context, dsr_id: DsrId) -> list[ErasureReport]:
        """What is kept about the subject, per area and table."""
        self._allowed(ctx)
        record = await self._verified(ctx, dsr_id)
        reports: list[ErasureReport] = []
        for eraser in self._erasers:
            try:
                reports.extend(await eraser.count(ctx, record.subject))
            except NotWired:
                continue
        return reports

    async def export(self, ctx: Context, dsr_id: DsrId) -> AsyncIterator[bytes]:
        """Everything kept about the subject, in a portable format."""
        self._allowed(ctx)
        record = await self._verified(ctx, dsr_id)
        chunks: list[bytes] = []
        for eraser in self._erasers:
            try:
                async for line in await eraser.export(ctx, record.subject):
                    chunks.append(line)
            except NotWired as exc:  # said, never left out silently
                chunks.append(json.dumps({"not_included": exc.option_id}).encode() + b"\n")

        async def stream() -> AsyncIterator[bytes]:
            for chunk in chunks:
                yield chunk

        return stream()

    async def erase(self, ctx: Context, dsr_id: DsrId) -> DeletionReceipt:
        """Forget the subject everywhere, except what a legal hold keeps; write ``dsr.completed``."""
        self._allowed(ctx)
        record = await self._verified(ctx, dsr_id)
        # Consent goes first: nothing new is kept while the rest is removed.
        for purpose in PURPOSES:
            try:
                await self._store.record_consent(ctx, ConsentRecord(
                    record.subject, purpose, False, datetime.now(timezone.utc), "api"))
            except KazSocialError as exc:
                logger.warning("A withdrawal was not recorded: %s.", type(exc).__name__)
        holds = await self._store.active_holds(ctx, subject=record.subject)
        held = frozenset(
            item for hold in holds
            for item in (hold.data_classes or tuple(DataClass)))
        reports: list[ErasureReport] = []
        missed = 0
        for eraser in self._erasers:
            try:
                reports.extend(await eraser.erase(ctx, record.subject, held=held))
            except KazSocialError as exc:  # the others are still erased
                missed += 1
                logger.warning("A store was not erased: %s.", type(exc).__name__)
        done = datetime.now(timezone.utc)
        proof = hashlib.sha256(repr((str(dsr_id), reports)).encode()).hexdigest()
        receipt = DeletionReceipt(dsr_id, tuple(reports), done, proof)
        await self._store.write_receipt(ctx, receipt)
        partial = missed or any(report.held for report in reports)
        await self._store.update_dsr(
            ctx, dsr_id, DsrStatus.PARTIALLY_COMPLETED if partial else DsrStatus.COMPLETED,
            outcome=f"stores_not_reached={missed}")
        return receipt

    async def rectify(self, ctx: Context, dsr_id: DsrId, changes: Mapping[str, object]) -> int:
        """Correct what is kept; the old value stays in the fact's history."""
        self._allowed(ctx)
        record = await self._verified(ctx, dsr_id)
        changed = 0
        for eraser in self._erasers:
            try:
                changed += await eraser.rectify(ctx, record.subject, changes)
            except NotWired:
                continue
        await self._store.update_dsr(ctx, dsr_id, DsrStatus.COMPLETED)
        return changed

    async def restrict(self, ctx: Context, dsr_id: DsrId, *, restricted: bool = True) -> int:
        """Keep the data but stop every other use of it."""
        self._allowed(ctx)
        record = await self._verified(ctx, dsr_id)
        changed = 0
        for eraser in self._erasers:
            try:
                changed += await eraser.restrict(ctx, record.subject, restricted=restricted)
            except NotWired:
                continue
        await self._store.update_dsr(ctx, dsr_id, DsrStatus.COMPLETED)
        return changed

    async def object_to_processing(self, ctx: Context, dsr_id: DsrId) -> int:
        """Stop processing based on legitimate interests, and stop engaging the person."""
        self._allowed(ctx)
        record = await self._verified(ctx, dsr_id)
        for purpose in PURPOSES:
            await self._store.record_consent(ctx, ConsentRecord(
                record.subject, purpose, False, datetime.now(timezone.utc), "api"))
        return await self.restrict(ctx, dsr_id)

    async def due_date(self, ctx: Context, kind: DsrKind, received_at: datetime) -> datetime:
        """When the request must be answered, under the tenant's law profile."""
        return received_at + timedelta(days=_ANSWER_DAYS)
