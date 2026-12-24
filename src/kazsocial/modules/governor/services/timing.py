"""Timing: quiet hours, blackout periods and posting caps decide when an account may post.

The stop-all switch is the effects area's check and runs before every
outward action as well; this service adds the behaviour rules on top.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import PolicyStorePort


@dataclass(frozen=True, slots=True)
class TimingDecision:
    """Whether an account may post now, and if not, why and when it may."""

    allowed: bool
    reason: str = ""  # quiet_hours, blackout, posting_cap, crisis
    next_allowed_at: datetime | None = None


class TimingService:
    """Says whether an account may post at a time."""

    def __init__(self, store: PolicyStorePort) -> None:
        self._store = store

    async def may_post(
        self, ctx: Context, account_id: ConnectedAccountId, action: str, at: datetime
    ) -> TimingDecision:
        """The combined decision of the rules below. The only function that decides it."""
        not_wired("governor.timing")

    async def in_quiet_hours(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> bool:
        """Whether *at* falls in the account's quiet hours, in its own time zone."""
        not_wired("governor.quiet_hours")

    async def in_blackout(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> bool:
        """Whether *at* falls in a blackout period."""
        not_wired("governor.blackout_periods")

    async def within_caps(
        self, ctx: Context, account_id: ConnectedAccountId, action: str, at: datetime
    ) -> bool:
        """Whether one more post of *kind* stays within the account's caps."""
        not_wired("governor.posting_caps")

    async def next_allowed(
        self, ctx: Context, account_id: ConnectedAccountId, action: str, after: datetime
    ) -> datetime:
        """The first time after *after* the account may post."""
        not_wired("governor.timing.next_allowed")
