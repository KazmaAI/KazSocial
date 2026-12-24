"""Knowledge over time: expiry, owner reminders, versions and retention."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.knowledge.ports import (
    DocumentId,
    DocumentVersionId,
    KnowledgeIndexPort,
    KnowledgeStorePort,
)


class KnowledgeLifecycle:
    """Expires, reminds, compares, restores and retains."""

    def __init__(self, store: KnowledgeStorePort, index: KnowledgeIndexPort) -> None:
        self._store = store
        self._index = index

    async def expire_due(self, ctx: Context, now: datetime) -> int:
        """Take documents and answers past their expiry out of search; the count."""
        not_wired("knowledge.expiry")

    async def remind_owners(self, ctx: Context, within_days: int) -> int:
        """Tell owners which of their documents expire soon; the count of reminders."""
        not_wired("knowledge.expiry.reminders")

    async def compare_versions(self, ctx: Context, older: DocumentVersionId, newer: DocumentVersionId) -> str:
        """What changed between two versions, as text."""
        not_wired("knowledge.versions.compare")

    async def restore_version(
        self, ctx: Context, document_id: DocumentId, version_id: DocumentVersionId
    ) -> None:
        """Make an older version current again."""
        not_wired("knowledge.versions.restore")

    async def apply_retention(self, ctx: Context, now: datetime) -> int:
        """Delete knowledge past its retention, unless a legal hold keeps it; the count."""
        not_wired("knowledge.retention")
