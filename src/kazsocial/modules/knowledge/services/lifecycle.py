"""Knowledge over time: expiry, owner reminders, versions and retention.

Reminders need the notifications area, and retention here would need legal
holds: both are not wired.
"""

from __future__ import annotations

import asyncio
import difflib
from dataclasses import replace
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect, not_wired
from kazsocial.modules.knowledge.ports import (
    AnswerState,
    DocumentId,
    DocumentState,
    DocumentVersionId,
    KnowledgeIndexPort,
    KnowledgeStorePort,
)
from kazsocial.modules.tenancy.ports import PageRequest


class KnowledgeLifecycle:
    """Expires, reminds, compares, restores and retains."""

    def __init__(self, store: KnowledgeStorePort, index: KnowledgeIndexPort) -> None:
        self._store = store
        self._index = index

    async def expire_due(self, ctx: Context, now: datetime) -> int:
        """Take documents and answers past their expiry out of search; the count.

        What this context may read but not change is left to one that may.
        """
        count = 0
        for document in await self._store.expiring(ctx, now):
            try:
                await self._store.set_state(ctx, document.id, DocumentState.EXPIRED, "")
                count += 1
            except RefusedBeforeEffect:
                continue
        due, cursor = [], None
        while True:
            page = await self._store.approved_answers(
                ctx, AnswerState.APPROVED, PageRequest(limit=200, cursor=cursor))
            due.extend(a for a in page.items if a.expires_at is not None and a.expires_at <= now)
            cursor = page.next_cursor
            if not cursor:
                break
        for answer in due:
            try:
                await self._store.save_approved_answer(ctx, replace(answer, state=AnswerState.EXPIRED))
                count += 1
            except RefusedBeforeEffect:
                continue
        return count

    async def remind_owners(self, ctx: Context, within_days: int) -> int:
        """Tell owners which of their documents expire soon; the count of reminders."""
        not_wired("knowledge.expiry.reminders")

    async def compare_versions(self, ctx: Context, older: DocumentVersionId, newer: DocumentVersionId) -> str:
        """What changed between two versions, as text."""
        before = await self._store.chunks(ctx, older)
        after = await self._store.chunks(ctx, newer)
        if not before or not after or before[0].document_id != after[0].document_id:
            raise RefusedBeforeEffect(
                "Choose two versions of one document. اختر إصدارين من مستند واحد.", reason="not_comparable")
        return await asyncio.to_thread(lambda: "\n".join(difflib.unified_diff(
            "\n".join(c.text for c in before).splitlines(),
            "\n".join(c.text for c in after).splitlines(), lineterm="")))

    async def restore_version(
        self, ctx: Context, document_id: DocumentId, version_id: DocumentVersionId
    ) -> None:
        """Make an older version current again."""
        document = await self._store.document(ctx, document_id)
        version = next(
            (v for v in await self._store.versions(ctx, document_id) if v.id == version_id), None)
        if (document.state is not DocumentState.INDEXED or version is None
                or not await self._store.chunks(ctx, version_id)):
            raise RefusedBeforeEffect(
                "That version cannot be restored. لا يمكن استعادة هذا الإصدار.", reason="not_restorable")
        await self._store.save_document(ctx, replace(document, current_version=version.version))

    async def apply_retention(self, ctx: Context, now: datetime) -> int:
        """Delete knowledge past its retention, unless a legal hold keeps it; the count."""
        not_wired("knowledge.retention")
