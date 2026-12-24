"""Community Notes: watched on the account's posts, and written by accounts admitted to write."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.governor.ports import ApprovalStore, KillSwitchPort
from kazsocial.modules.effects.ports import EffectJournalPort
from kazsocial.modules.channels.ports import NotificationStore
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XCommunityNoteId, XCommunityNoteRecord, XContentRecordsPort, XNoteInfo,
    XNoteRequest, XPage, XPost, XPostRef,
)


class XCommunityNotesService:
    """Watches Community Notes on the organisation's posts, and writes notes where allowed."""

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, journal: EffectJournalPort,
        kill_switches: KillSwitchPort, approvals: ApprovalStore, notifications: NotificationStore,
    ) -> None:
        self._api = api
        self._records = records
        self._journal = journal
        self._kill_switches = kill_switches
        self._approvals = approvals
        self._notifications = notifications

    async def watch_own_posts(self, ctx: Context, account_id: XAccountId) -> int:
        """Alert when a note appears on one of the account's posts; the number found."""
        not_wired("x.workflow.notes.watch")

    async def eligible_posts(self, ctx: Context, account_id: XAccountId) -> XPage[XPost]:
        """Posts eligible for notes."""
        not_wired("x.workflow.notes.eligible")

    async def written(self, ctx: Context, account_id: XAccountId) -> XPage[XNoteInfo]:
        """Notes the account wrote."""
        not_wired("x.workflow.notes.written")

    async def evaluate(
        self, ctx: Context, account_id: XAccountId, post: XPostRef, text: str,
    ) -> Mapping[str, object]:
        """X's evaluation of a draft note."""
        not_wired("x.workflow.notes.evaluate")

    async def write(self, ctx: Context, account_id: XAccountId, note: XNoteRequest) -> EffectResult:
        """Write a note, after approval."""
        not_wired("x.workflow.notes.write")

    async def delete(self, ctx: Context, note_id: XCommunityNoteId) -> EffectResult:
        """Delete a note."""
        not_wired("x.workflow.notes.delete")

    async def notes(
        self, ctx: Context, account_id: XAccountId, *, on_own_posts: bool | None = None,
    ) -> tuple[XCommunityNoteRecord, ...]:
        """Notes kept."""
        not_wired("x.workflow.notes.list")
