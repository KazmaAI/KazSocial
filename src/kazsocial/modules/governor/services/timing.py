"""Timing: quiet hours, blackout periods and posting caps decide when an account may post.

The stop-all switch is the effects area's check and runs before every
outward action as well; this service adds the behaviour rules on top. The
governor's quota step reads the same rules through the same functions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.conversations.ports import ConnectedAccountId, action_visibility
from kazsocial.modules.governor.ports import (
    REMOVAL_ONLY_ACTIONS,
    BlackoutPeriod,
    CrisisLevel,
    PolicyStorePort,
    PostingCaps,
    QuietHours,
)

#: Actions that add no words, which no posting cap counts.
#: A deletion is not a removal-only action: the stop switch still holds it, and
#: it still needs its own approval. It only stays out of the posting caps.
_UNCOUNTED = REMOVAL_ONLY_ACTIONS | {
    "conversations.delete", "conversations.react", "conversations.follow",
}


def send_kind(registries: object, action: str, interaction_id: object) -> str | None:
    """``dm``, ``reply`` or ``post`` for a cap; None when the action is not counted."""
    if str(action) in _UNCOUNTED:
        return None
    if action_visibility(registries, str(action)) == "private":
        return "dm"
    return "post" if interaction_id is None else "reply"


def cap_wait(
    caps: PostingCaps, sent: tuple[tuple[datetime, str], ...], kind: str, now: datetime,
) -> datetime | None:
    """When one more of *kind* stays within the caps. None: it does now.

    *sent* is (when, kind) for what was allowed in the last day.
    """
    waits = []
    if caps.min_gap_minutes > 0 and sent:
        waits.append(max(when for when, _ in sent) + timedelta(minutes=caps.min_gap_minutes))
    limits = {
        "post": ((caps.posts_per_hour, 1), (caps.posts_per_day, 24)),
        "reply": ((caps.replies_per_hour, 1), (caps.replies_per_day, 24)),
        "dm": ((caps.dms_per_day, 24),),
    }[kind]
    for limit, hours in limits:
        if limit is None:
            continue
        span = timedelta(hours=hours)
        inside = sorted(when for when, what in sent if what == kind and when > now - span)
        if len(inside) >= limit:
            # A cap of nothing lets nothing out: look again after the window.
            waits.append(now + span if limit == 0 else inside[len(inside) - limit] + span)
    later = [moment for moment in waits if moment > now]
    return max(later) if later else None


def counted(registries: object, rows: tuple[tuple, ...], draft_id=None, interaction_id=None):
    """(when, kind) of each send in *rows*, once each, without the one being asked about."""
    found: dict = {}
    for when, action, interaction, draft, decision in rows:
        if draft_id is not None and draft == draft_id:
            continue
        if draft_id is None and interaction_id is not None and interaction == interaction_id:
            continue
        kind = send_kind(registries, action, interaction)
        if kind is not None:
            found[(draft or interaction or decision, kind)] = (when, kind)
    return tuple(found.values())


@dataclass(frozen=True, slots=True)
class TimingDecision:
    """Whether an account may post now, and if not, why and when it may."""

    allowed: bool
    reason: str = ""  # quiet_hours, blackout, posting_cap, crisis
    next_allowed_at: datetime | None = None


class TimingService:
    """Says whether an account may post at a time, and keeps the rules that say so."""

    def __init__(
        self, store: PolicyStorePort, people: object | None = None, registries: object | None = None,
    ) -> None:
        self._store = store
        self._people = people
        self._registries = registries

    async def save_quiet_hours(self, ctx: Context, quiet: QuietHours):
        """Add or change quiet hours. With no time zone, the organisation's is used."""
        ctx.require("settings.manage")
        if quiet.time_zone:
            try:
                ZoneInfo(quiet.time_zone)
            except Exception as exc:
                raise ConfigError("That time zone is not known. المنطقة الزمنية غير معروفة.") from exc
        if not quiet.weekdays or any(day not in range(7) for day in quiet.weekdays):
            raise ConfigError("Name the days, 0 to 6. حدّد الأيام من 0 إلى 6.")
        if quiet.start == quiet.end:
            raise ConfigError("Quiet hours need a start and an end. للهدوء بداية ونهاية مختلفتان.")
        if quiet.workspace_id is None:
            raise ConfigError("Name the workspace. حدّد مساحة العمل.")
        return await self._store.save_quiet_hours(ctx, quiet)

    async def save_blackout(self, ctx: Context, period: BlackoutPeriod):
        """Add or change a period when nothing is posted."""
        ctx.require("settings.manage")
        if period.start.tzinfo is None or period.end.tzinfo is None or period.end <= period.start:
            raise ConfigError(
                "A period has a start and a later end, each with its offset. "
                "للفترة بداية ونهاية بعدها، ولكل منهما فرق التوقيت.")
        return await self._store.save_blackout_period(ctx, period)

    async def save_caps(self, ctx: Context, caps: PostingCaps) -> None:
        """Set how often an account may post, reply and send."""
        ctx.require("settings.manage")
        limits = (caps.posts_per_hour, caps.posts_per_day, caps.replies_per_hour,
                  caps.replies_per_day, caps.dms_per_day, caps.min_gap_minutes)
        if any(item is not None and item < 0 for item in limits) or caps.min_gap_minutes is None:
            raise ConfigError("A cap is nothing or more. السقف صفر أو أكثر.")
        await self._store.save_posting_caps(ctx, caps)

    async def _workspace(self, ctx: Context, account_id):
        return (await self._people.get_account(ctx, account_id)).workspace_id  # type: ignore[union-attr]

    async def may_post(
        self, ctx: Context, account_id: ConnectedAccountId, action: str, at: datetime
    ) -> TimingDecision:
        """The combined decision of the rules below, as the governor's quota step reads them."""
        ctx.require("settings.view")
        from kazsocial.modules.governor.services.decide import _quiet, _quiet_ends

        workspace_id = await self._workspace(ctx, account_id)
        mode = await self._store.crisis_mode(ctx, workspace_id)
        if mode.level is CrisisLevel.ACTIVE:
            return TimingDecision(False, "crisis")
        for period in await self._store.blackout_periods(ctx, at):
            if (
                not period.archived and period.workspace_id in (None, workspace_id)
                and (not period.account_ids or account_id in period.account_ids)
                and period.start <= at < period.end
            ):
                return TimingDecision(False, "blackout", period.end)
        rules = tuple(
            rule for rule in await self._store.quiet_hours(ctx)
            if rule.workspace_id in (None, workspace_id))
        found = _quiet(rules, account_id, at)
        if found == "hold":
            return TimingDecision(False, "quiet_hours", _quiet_ends(rules, account_id, at))
        if found != "allow":
            return TimingDecision(False, "quiet_hours")
        caps = await self._store.posting_caps(ctx, account_id)
        kind = send_kind(self._registries, action, None)
        if caps is not None and kind is not None:
            rows = await self._store.allowed_since(ctx, account_id, at - timedelta(days=1))
            wait = cap_wait(caps, counted(self._registries, rows), kind, at)
            if wait is not None:
                return TimingDecision(False, "posting_cap", wait)
        return TimingDecision(True)

    async def in_quiet_hours(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> bool:
        """Whether *at* falls in the account's quiet hours, in its own time zone."""
        ctx.require("settings.view")
        from kazsocial.modules.governor.services.decide import _quiet

        workspace_id = await self._workspace(ctx, account_id)
        rules = tuple(
            rule for rule in await self._store.quiet_hours(ctx)
            if rule.workspace_id in (None, workspace_id))
        return _quiet(rules, account_id, at) != "allow"

    async def in_blackout(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> bool:
        """Whether *at* falls in a blackout period."""
        ctx.require("settings.view")
        workspace_id = await self._workspace(ctx, account_id)
        return any(
            not period.archived and period.workspace_id in (None, workspace_id)
            and (not period.account_ids or account_id in period.account_ids)
            and period.start <= at < period.end
            for period in await self._store.blackout_periods(ctx, at)
        )

    async def within_caps(
        self, ctx: Context, account_id: ConnectedAccountId, action: str, at: datetime
    ) -> bool:
        """Whether one more of *action* stays within the account's caps. A reply is a post here."""
        ctx.require("settings.view")
        caps = await self._store.posting_caps(ctx, account_id)
        kind = send_kind(self._registries, action, None)
        if caps is None or kind is None:
            return True
        rows = await self._store.allowed_since(ctx, account_id, at - timedelta(days=1))
        return cap_wait(caps, counted(self._registries, rows), kind, at) is None

    async def next_allowed(
        self, ctx: Context, account_id: ConnectedAccountId, action: str, after: datetime
    ) -> datetime:
        """The first time after *after* the account may post."""
        moment = after.astimezone(timezone.utc)
        for _ in range(50):
            found = await self.may_post(ctx, account_id, action, moment)
            if found.allowed:
                return moment
            if found.next_allowed_at is None or found.next_allowed_at <= moment:
                break
            moment = found.next_allowed_at
        raise ConfigError("No time can be named now. لا يمكن تحديد وقت الآن.")
