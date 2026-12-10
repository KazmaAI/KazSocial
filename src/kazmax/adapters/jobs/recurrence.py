"""Recurrence rules: cron and RFC 5545 RRULE."""

from __future__ import annotations

from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.base import Adapter
from kazmax.ports.scheduling import Recurrence, RecurrencePort


class CronRecurrence(Adapter, RecurrencePort):
    """Cron schedules. Stub: every method raises NotWired.

    Five-field cron expressions evaluated in the schedule's time zone through croniter.
    """

    option_id = "schedule.recurrence.cron"

    async def validate(self, ctx: Context, recurrence: Recurrence) -> list[str]:
        self._not_wired()

    async def next_times(
        self, ctx: Context, recurrence: Recurrence, *, after: datetime, count: int = 10
    ) -> list[datetime]:
        self._not_wired()

    async def describe(self, ctx: Context, recurrence: Recurrence) -> Bilingual:
        self._not_wired()


class RRuleRecurrence(Adapter, RecurrencePort):
    """Recurrence rules (RRULE). Stub: every method raises NotWired.

    RFC 5545 RRULE through dateutil.rrule with zoneinfo time zones.
    """

    option_id = "schedule.recurrence.rrule"

    async def validate(self, ctx: Context, recurrence: Recurrence) -> list[str]:
        self._not_wired()

    async def next_times(
        self, ctx: Context, recurrence: Recurrence, *, after: datetime, count: int = 10
    ) -> list[datetime]:
        self._not_wired()

    async def describe(self, ctx: Context, recurrence: Recurrence) -> Bilingual:
        self._not_wired()
