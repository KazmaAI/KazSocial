"""Drafts and publications every network shares. A stub: every method raises NotWired."""

from __future__ import annotations

from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.conversations.ports import (
    ConnectedAccountId,
    ConversationStorePort,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    Publication,
    PublicationId,
)


class DraftService:
    """List, edit, approve, schedule and publish a draft. The network sends it."""

    def __init__(self, store: ConversationStorePort) -> None:
        self._store = store

    async def list(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
    ) -> PageOf[Draft]:
        """Drafts, newest first."""
        not_wired("conversations.draft.list")

    async def get(self, ctx: Context, draft_id: DraftId) -> Draft:
        """One draft."""
        not_wired("conversations.draft.get")

    async def create(self, ctx: Context, draft: Draft, first: DraftVersion) -> DraftId:
        """A new draft and its first version."""
        not_wired("conversations.draft.create")

    async def edit(self, ctx: Context, version: DraftVersion) -> int:
        """A new version. Versions are not rewritten."""
        not_wired("conversations.draft.edit")

    async def versions(self, ctx: Context, draft_id: DraftId) -> tuple[DraftVersion, ...]:
        """Every version, oldest first. This is the draft's history."""
        not_wired("conversations.draft.versions")

    async def restore(self, ctx: Context, draft_id: DraftId, number: int) -> int:
        """Copy an earlier version in as the newest version."""
        not_wired("conversations.draft.restore")

    async def submit(self, ctx: Context, draft_id: DraftId) -> None:
        """Send the draft for approval. The governor decides."""
        not_wired("conversations.draft.submit")

    async def schedule(self, ctx: Context, draft_id: DraftId, at: datetime) -> None:
        """Book the draft. Scheduling owns the time."""
        not_wired("conversations.draft.schedule")

    async def unschedule(self, ctx: Context, draft_id: DraftId) -> None:
        """Take the draft off the schedule."""
        not_wired("conversations.draft.unschedule")

    async def withdraw(self, ctx: Context, draft_id: DraftId) -> None:
        """Stop the draft. The row stays, with state discarded."""
        not_wired("conversations.draft.withdraw")

    async def delete(self, ctx: Context, draft_id: DraftId) -> None:
        """Remove the draft. Its publication and its agent run stay."""
        not_wired("conversations.draft.delete")

    async def publish(self, ctx: Context, draft_id: DraftId) -> PublicationId:
        """Record the publication. The network sends it after a permit."""
        not_wired("conversations.draft.publish")

    async def set_state(self, ctx: Context, draft_id: DraftId, state: DraftState) -> None:
        """Move the draft: submitted, approved, published and so on."""
        not_wired("conversations.draft.state")

    async def publication(self, ctx: Context, publication_id: PublicationId) -> Publication:
        """One publication."""
        not_wired("conversations.publication.get")

    async def publications(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
    ) -> PageOf[Publication]:
        """Publications, newest first."""
        not_wired("conversations.publication.list")
