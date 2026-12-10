"""Timing: quiet hours, blackout periods and posting caps decide when an account may post.

The stop-all switch is the effects area's check and runs before every
outward action as well; this service adds the behaviour rules on top.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.ports.agent import DraftKind
from kazmax.ports.behaviour import BehaviourStorePort
from kazmax.ports.x import XAccountId


@dataclass(frozen=True, slots=True)
class TimingDecision:
    """Whether an account may post now, and if not, why and when it may."""

    allowed: bool
    reason: str = ""  # quiet_hours, blackout, posting_cap, crisis
    next_allowed_at: datetime | None = None


class TimingService:
    """Says whether an account may post at a time."""

    def __init__(self, store: BehaviourStorePort) -> None:
        self._store = store

    async def may_post(
        self, ctx: Context, x_account_id: XAccountId, kind: DraftKind, at: datetime
    ) -> TimingDecision:
        """The combined decision of the rules below. The only function that decides it."""
        not_wired("behaviour.timing")

    async def in_quiet_hours(self, ctx: Context, x_account_id: XAccountId, at: datetime) -> bool:
        """Whether *at* falls in the account's quiet hours, in its own time zone."""
        not_wired("behaviour.quiet_hours")

    async def in_blackout(self, ctx: Context, x_account_id: XAccountId, at: datetime) -> bool:
        """Whether *at* falls in a blackout period."""
        not_wired("behaviour.blackout_periods")

    async def within_caps(
        self, ctx: Context, x_account_id: XAccountId, kind: DraftKind, at: datetime
    ) -> bool:
        """Whether one more post of *kind* stays within the account's caps."""
        not_wired("behaviour.posting_caps")

    async def next_allowed(
        self, ctx: Context, x_account_id: XAccountId, kind: DraftKind, after: datetime
    ) -> datetime:
        """The first time after *after* the account may post."""
        not_wired("behaviour.timing.next_allowed")
