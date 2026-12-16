"""X lists: created, kept in step and read."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.modules.governor.ports import KillSwitchPort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XListId, XListMemberRecord, XListRecord, XListRef, XListSpec,
    XPage, XPost, XReadOptions, XUserRef,
)


class XListService:
    """Manages the account's X lists and their members."""

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, journal: EffectJournalPort,
        kill_switches: KillSwitchPort,
    ) -> None:
        self._api = api
        self._records = records
        self._journal = journal
        self._kill_switches = kill_switches

    async def create(self, ctx: Context, account_id: XAccountId, spec: XListSpec) -> XListRecord:
        """Create a list on X and keep it."""
        not_wired("x.workflow.lists.create")

    async def update(self, ctx: Context, list_id: XListId, spec: XListSpec) -> None:
        """Change a list."""
        not_wired("x.workflow.lists.update")

    async def delete(self, ctx: Context, list_id: XListId) -> None:
        """Delete a list on X."""
        not_wired("x.workflow.lists.delete")

    async def add_member(self, ctx: Context, list_id: XListId, x_user: XUserRef) -> EffectResult:
        """Add a member."""
        not_wired("x.workflow.lists.add_member")

    async def remove_member(self, ctx: Context, list_id: XListId, x_user: XUserRef) -> EffectResult:
        """Remove a member."""
        not_wired("x.workflow.lists.remove_member")

    async def sync_members(self, ctx: Context, list_id: XListId) -> int:
        """Add and remove members on X to match the kept list."""
        not_wired("x.workflow.lists.sync")

    async def members(self, ctx: Context, list_id: XListId) -> tuple[XListMemberRecord, ...]:
        """Members as kept."""
        not_wired("x.workflow.lists.members")

    async def timeline(
        self, ctx: Context, list_id: XListId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts of members."""
        not_wired("x.workflow.lists.timeline")

    async def follow(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, follow: bool = True,
    ) -> EffectResult:
        """Follow or unfollow."""
        not_wired("x.workflow.lists.follow")

    async def pin(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, pinned: bool = True,
    ) -> EffectResult:
        """Pin or unpin."""
        not_wired("x.workflow.lists.pin")

    async def lists(self, ctx: Context, account_id: XAccountId) -> tuple[XListRecord, ...]:
        """Lists kept for the account."""
        not_wired("x.workflow.lists.list")

    async def import_lists(self, ctx: Context, account_id: XAccountId) -> int:
        """Copy owned lists."""
        not_wired("x.workflow.lists.import")
