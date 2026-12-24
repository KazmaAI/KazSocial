"""The scheduler: schedules that fire jobs under their tenant, slots, and the times posting is allowed.

Times are stored in UTC and shown in the member's time zone and calendar. Holidays and weekends are
this module's. Blackouts, quiet hours and the stop switch are the governor's: this module requires the
governor and does not decide them. A post then takes the same path as any other (the governor's permit,
the effect journal). The install-wide tick runs on the leader only.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.jobs.ports import JobQueuePort, LeasePort
from kazsocial.modules.jobs.ports import (
    CalendarSystem,
    CalendarSystemPort,
    HolidaySourcePort,
    Recurrence,
    RecurrencePort,
)
from kazsocial.modules.scheduling.ports import (
    BlockReason, ScheduleId, ScheduleSpec, ScheduleStorePort, SlotId,
)

logger = logging.getLogger(__name__)


class SchedulingService:
    """Schedules posts and jobs, fills slots and answers "may this be posted at that time?"."""

    def __init__(
        self,
        store: ScheduleStorePort,
        recurrence: RecurrencePort,
        calendars: Sequence[CalendarSystemPort],
        holidays: HolidaySourcePort,
        jobs: JobQueuePort,
        leases: LeasePort,
    ) -> None:
        self._store = store
        self._recurrence = recurrence
        self._calendars = calendars
        self._holidays = holidays
        self._jobs = jobs
        self._leases = leases

    async def schedule_once(self, ctx: Context, spec: ScheduleSpec) -> ScheduleId:
        """Fire once at ``spec.recurrence.starts_at`` (moved to the next allowed time when blocked)."""
        not_wired("schedule.once")

    async def schedule_recurring(self, ctx: Context, spec: ScheduleSpec) -> ScheduleId:
        """Fire on a cron or RRULE recurrence, in the schedule's time zone."""
        not_wired("schedule.recurring")

    async def define_slots(self, ctx: Context, recurrence: Recurrence, *, workspace_id: UUID) -> ScheduleId:
        """A slot queue: posting times that approved drafts fill in order."""
        not_wired("schedule.slots")

    async def fill_next_slot(self, ctx: Context, schedule_id: ScheduleId, draft_id: UUID) -> SlotId:
        """Put a draft in the next free slot that is allowed."""
        not_wired("schedule.slots.fill")

    async def reschedule(self, ctx: Context, schedule_id: ScheduleId, at: datetime) -> None:
        """Move a one-off schedule."""
        not_wired("schedule.reschedule")

    async def pause(self, ctx: Context, schedule_id: ScheduleId) -> None:
        """Stop firing until resumed."""
        not_wired("schedule.pause")

    async def resume(self, ctx: Context, schedule_id: ScheduleId) -> None:
        """Fire again from the next time after now (missed times are not replayed)."""
        not_wired("schedule.resume")

    async def cancel(self, ctx: Context, schedule_id: ScheduleId) -> None:
        """Stop for good."""
        not_wired("schedule.cancel")

    async def fire_due(self, now: datetime, *, limit: int = 100) -> int:
        """The tick, on the leader: claim due schedules across tenants and queue their jobs.

        Each schedule then runs under its own tenant; nothing runs with no tenant.
        """
        not_wired("schedule.tick")

    async def blocked_by(
        self, ctx: Context, at: datetime, *, account_id: ConnectedAccountId | None = None
    ) -> list[BlockReason]:
        """Why posting at *at* is not allowed.

        Holidays and weekends come from this module. Blackout, quiet hours and the stop switch come
        from the governor for *account_id*. This method does not decide those three.
        """
        not_wired("schedule.blackouts")

    async def next_allowed_time(
        self, ctx: Context, after: datetime, *, account_id: ConnectedAccountId | None = None
    ) -> datetime:
        """The first time after *after* when posting is allowed.

        Blackouts, quiet hours and the stop switch come from the governor.
        """
        not_wired("schedule.next_allowed")

    async def local_time(self, ctx: Context, at: datetime, timezone: str) -> datetime:
        """*at* in an IANA time zone, across daylight-saving changes."""
        not_wired("schedule.time_zones")

    async def describe_date(
        self, ctx: Context, day: date, *, systems: Sequence[CalendarSystem], locale: Locale
    ) -> Bilingual:
        """*day* in each calendar system, such as "12 March 2026 / 23 Ramadan 1447"."""
        not_wired("schedule.dual_calendar")
