"""Drafts and publications every network shares. A stub: every method raises NotWired."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.kinds import require_stored_action
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    ConversationStorePort,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    Publication,
    PublicationId,
    PublicationState,
)


class DraftService:
    """List, edit, approve, schedule and publish a draft. The network sends it."""

    def __init__(self, store: ConversationStorePort, registries: object | None = None) -> None:
        self._store = store
        self._registries = registries

    async def list(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, *,
        states: frozenset[DraftState] = frozenset(),
    ) -> PageOf[Draft]:
        """Drafts, newest first. Every state when *states* is empty."""
        not_wired("conversations.draft.list")

    async def get(self, ctx: Context, draft_id: DraftId) -> Draft:
        """One draft."""
        not_wired("conversations.draft.get")

    async def create(self, ctx: Context, draft: Draft, first: DraftVersion) -> Draft:
        """A new draft and its first version.

        The account, the action and the author are on *draft*. The wording is
        *first*. Fields only one network has are ``extras``.
        """
        require_stored_action(self._registries, draft)
        not_wired("conversations.draft.create")

    async def edit(self, ctx: Context, version: DraftVersion) -> DraftVersion:
        """A new version. Versions are not rewritten."""
        not_wired("conversations.draft.edit")

    async def versions(self, ctx: Context, draft_id: DraftId) -> tuple[DraftVersion, ...]:
        """Every version, oldest first. This is the draft's history."""
        not_wired("conversations.draft.versions")

    async def restore(self, ctx: Context, draft_id: DraftId, number: int) -> DraftVersion:
        """Copy an earlier version in as the newest version."""
        not_wired("conversations.draft.restore")

    async def submit(self, ctx: Context, draft_id: DraftId) -> UUID:
        """Send the draft for approval. The result is the approval request id."""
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
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, *,
        states: frozenset[PublicationState] = frozenset(),
    ) -> PageOf[Publication]:
        """Publications, newest first. Every state when *states* is empty."""
        not_wired("conversations.publication.list")
