"""Engagement: likes, reposts, follows, bookmarks, mutes, blocks and hidden replies, under policy."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.governor.ports import KillSwitchPort
from kazsocial.modules.behaviour.ports import BehaviourStorePort
from kazsocial.modules.effects.ports import EffectJournalPort
from kazsocial.modules.scheduling.ports import ScheduleStorePort
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XEngagementKind, XPolicyDecision, XPostRef, XUserRef,
)


class XEngagementService:
    """Takes engagement actions through the effect journal, after the engagement policy.

    X's automation rules forbid automated likes and bulk follows: by default these
    actions need a person.
    """

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, journal: EffectJournalPort,
        kill_switches: KillSwitchPort, behaviour: BehaviourStorePort, schedules: ScheduleStorePort,
    ) -> None:
        self._api = api
        self._records = records
        self._journal = journal
        self._kill_switches = kill_switches
        self._behaviour = behaviour
        self._schedules = schedules

    async def like(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> EffectResult:
        """Like a post."""
        not_wired("x.workflow.engage.like")

    async def unlike(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> EffectResult:
        """Remove a like."""
        not_wired("x.workflow.engage.unlike")

    async def repost(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> EffectResult:
        """Repost a post."""
        not_wired("x.workflow.engage.repost")

    async def undo_repost(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> EffectResult:
        """Undo a repost."""
        not_wired("x.workflow.engage.unrepost")

    async def follow(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> EffectResult:
        """Follow an account."""
        not_wired("x.workflow.engage.follow")

    async def unfollow(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> EffectResult:
        """Unfollow an account."""
        not_wired("x.workflow.engage.unfollow")

    async def bookmark(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> EffectResult:
        """Bookmark a post."""
        not_wired("x.workflow.engage.bookmark")

    async def remove_bookmark(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> EffectResult:
        """Remove a bookmark."""
        not_wired("x.workflow.engage.unbookmark")

    async def mute(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> EffectResult:
        """Mute an account."""
        not_wired("x.workflow.engage.mute")

    async def unmute(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> EffectResult:
        """Unmute an account."""
        not_wired("x.workflow.engage.unmute")

    async def block(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> EffectResult:
        """Block an account."""
        not_wired("x.workflow.engage.block")

    async def unblock(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> EffectResult:
        """Unblock an account."""
        not_wired("x.workflow.engage.unblock")

    async def hide_reply(
        self, ctx: Context, account_id: XAccountId, post: XPostRef, hidden: bool = True,
    ) -> EffectResult:
        """Hide or unhide a reply under one of the account's posts."""
        not_wired("x.workflow.engage.hide_reply")

    async def check_policy(
        self, ctx: Context, account_id: XAccountId, kind: XEngagementKind, *, automated: bool,
    ) -> XPolicyDecision:
        """The engagement policy and X's automation rules."""
        not_wired("x.workflow.engage.policy")

    async def schedule_repost(
        self, ctx: Context, account_id: XAccountId, post: XPostRef, at: datetime,
    ) -> UUID:
        """Book a repost into the schedule; the schedule slot id."""
        not_wired("x.workflow.engage.schedule_repost")
