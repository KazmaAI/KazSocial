"""Recurrence rules: cron and RFC 5545 RRULE."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.base import Adapter
from kazsocial.modules.jobs.ports import Recurrence, RecurrencePort


class CronRecurrence(Adapter, RecurrencePort):
    """Cron schedules. Stub: every method raises NotWired.

    Five-field cron expressions evaluated in the schedule's time zone through croniter.
    """

    option_id = "jobs.recurrence.cron"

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

    option_id = "jobs.recurrence.rrule"

    async def validate(self, ctx: Context, recurrence: Recurrence) -> list[str]:
        self._not_wired()

    async def next_times(
        self, ctx: Context, recurrence: Recurrence, *, after: datetime, count: int = 10
    ) -> list[datetime]:
        self._not_wired()

    async def describe(self, ctx: Context, recurrence: Recurrence) -> Bilingual:
        self._not_wired()
