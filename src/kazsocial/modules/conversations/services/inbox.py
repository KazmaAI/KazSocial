"""The inbox every network shares. A stub: every method raises NotWired."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.ports import (
    ConversationStorePort,
    DraftId,
    InboxFilter,
    InboxItem,
    InboxItemId,
    InboxStatus,
    InteractionId,
)


class InboxService:
    """One inbox for every network: assignment, status, snooze, labels and escalation."""

    def __init__(self, store: ConversationStorePort) -> None:
        self._store = store

    async def items(
        self, ctx: Context, workspace_id: WorkspaceId, query: InboxFilter, page: PageRequest,
    ) -> PageOf[InboxItem]:
        """Inbox items of one workspace, newest first.

        The table has no workspace column. The service uses the accounts of
        *workspace_id*.
        """
        not_wired("conversations.inbox.list")

    async def item(self, ctx: Context, item_id: InboxItemId) -> InboxItem:
        """One inbox item."""
        not_wired("conversations.inbox.get")

    async def add(self, ctx: Context, item: InboxItem) -> InboxItem:
        """Put one interaction in the inbox.

        The kind, the source and the author are the interaction.
        """
        not_wired("conversations.inbox.add")

    async def assign(self, ctx: Context, item_id: InboxItemId, member_id: MemberId | None) -> None:
        """Assign the item, or clear the assignee when *member_id* is None."""
        not_wired("conversations.inbox.assign")

    async def set_status(self, ctx: Context, item_id: InboxItemId, status: InboxStatus) -> None:
        """Mark the item handled, ignored or open. Closing an item uses this."""
        not_wired("conversations.inbox.status")

    async def snooze(self, ctx: Context, item_id: InboxItemId, until: datetime) -> None:
        """Hide the item until *until*."""
        not_wired("conversations.inbox.snooze")

    async def label(self, ctx: Context, item_id: InboxItemId, labels: tuple[str, ...]) -> None:
        """Replace the item's labels."""
        not_wired("conversations.inbox.label")

    async def escalate(self, ctx: Context, item_id: InboxItemId, reason: str) -> None:
        """Raise the item. The reason is recorded with the escalation."""
        not_wired("conversations.inbox.escalate")

    async def counts(
        self, ctx: Context, workspace_id: WorkspaceId, query: InboxFilter,
    ) -> Mapping[InboxStatus, int]:
        """How many items of one workspace are in each status."""
        not_wired("conversations.inbox.counts")

    async def dismiss(self, ctx: Context, interaction_id: InteractionId) -> None:
        """Dismiss the interaction. Its inbox item becomes ignored.

        A dismissal asks ``ConversationStorePort.release_interaction_text``.
        """
        not_wired("conversations.inbox.dismiss")

    async def draft_reply(self, ctx: Context, interaction_id: InteractionId) -> DraftId:
        """Open a draft that replies to this interaction. Nothing is sent."""
        not_wired("conversations.inbox.reply")
