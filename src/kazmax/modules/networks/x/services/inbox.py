"""The unified inbox: mentions, replies, quotes, DMs, X Chat and monitor matches in one place."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import MemberId, WorkspaceId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.behaviour.ports import BehaviourStorePort
from kazmax.ports.notifications import NotificationStore
from kazmax.modules.networks.x.ports import (
    XAccountId, XContentRecordsPort, XInboxFilter, XInboxItem, XInboxItemId, XInboxKind, XInboxStatus,
    XUserRef,
)


class XInboxService:
    """One inbox per workspace, with assignment, status, snooze, labels and escalation."""

    def __init__(
        self, records: XContentRecordsPort, notifications: NotificationStore, behaviour: BehaviourStorePort,
    ) -> None:
        self._records = records
        self._notifications = notifications
        self._behaviour = behaviour

    async def items(
        self, ctx: Context, workspace_id: WorkspaceId, filters: XInboxFilter, page: PageRequest,
    ) -> PageOf[XInboxItem]:
        """Inbox items, newest first."""
        not_wired("x.workflow.inbox.list")

    async def item(self, ctx: Context, item_id: XInboxItemId) -> XInboxItem:
        """One item."""
        not_wired("x.workflow.inbox.get")

    async def add(
        self, ctx: Context, kind: XInboxKind, account_id: XAccountId, source_id: UUID, *,
        author: XUserRef | None = None,
    ) -> XInboxItem:
        """Put a received mention, message or match in the inbox."""
        not_wired("x.workflow.inbox.add")

    async def assign(self, ctx: Context, item_id: XInboxItemId, member_id: MemberId | None) -> None:
        """Assign, or unassign with None."""
        not_wired("x.workflow.inbox.assign")

    async def set_status(self, ctx: Context, item_id: XInboxItemId, status: XInboxStatus) -> None:
        """Change an item's status."""
        not_wired("x.workflow.inbox.status")

    async def snooze(self, ctx: Context, item_id: XInboxItemId, until: datetime) -> None:
        """Hide an item until *until*."""
        not_wired("x.workflow.inbox.snooze")

    async def label(self, ctx: Context, item_id: XInboxItemId, labels: frozenset[str]) -> None:
        """Replace an item's labels."""
        not_wired("x.workflow.inbox.label")

    async def escalate(self, ctx: Context, item_id: XInboxItemId, reason: str) -> None:
        """Raise an item to the escalation rules."""
        not_wired("x.workflow.inbox.escalate")

    async def counts(self, ctx: Context, workspace_id: WorkspaceId) -> Mapping[XInboxStatus, int]:
        """How many items are in each status."""
        not_wired("x.workflow.inbox.counts")
