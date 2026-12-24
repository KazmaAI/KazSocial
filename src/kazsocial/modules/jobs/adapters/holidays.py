"""Sources of public holidays."""

from __future__ import annotations

from datetime import date

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.jobs.ports import CalendarDay, CalendarId, HolidaySourcePort


class PythonHolidaysSource(Adapter, HolidaySourcePort):
    """Holidays from the holidays package. Stub: every method raises NotWired.

    The holidays package's country calendars, including KW, SA, AE, QA, BH and OM; Hijri holidays are
    estimates until confirmed.
    """

    option_id = "jobs.holidays.python_holidays"

    async def days(self, ctx: Context, country: str, start: date, end: date) -> list[CalendarDay]:
        self._not_wired()

    async def refresh(self, ctx: Context, calendar_id: CalendarId) -> int:
        self._not_wired()

    async def countries(self) -> list[str]:
        self._not_wired()


class IcsHolidaySource(Adapter, HolidaySourcePort):
    """Holidays from an iCalendar feed. Stub: every method raises NotWired.

    RFC 5545 iCalendar feeds (a government's published calendar), fetched through the pinned HTTP client.
    """

    option_id = "jobs.holidays.ics"

    async def days(self, ctx: Context, country: str, start: date, end: date) -> list[CalendarDay]:
        self._not_wired()

    async def refresh(self, ctx: Context, calendar_id: CalendarId) -> int:
        self._not_wired()

    async def countries(self) -> list[str]:
        self._not_wired()


class TableHolidaySource(Adapter, HolidaySourcePort):
    """Holidays entered by the organisation. Stub: every method raises NotWired.

    Days an admin enters in calendar_days; the way to confirm a holiday set by moon sighting.
    """

    option_id = "jobs.holidays.table"

    async def days(self, ctx: Context, country: str, start: date, end: date) -> list[CalendarDay]:
        self._not_wired()

    async def refresh(self, ctx: Context, calendar_id: CalendarId) -> int:
        self._not_wired()

    async def countries(self) -> list[str]:
        self._not_wired()
