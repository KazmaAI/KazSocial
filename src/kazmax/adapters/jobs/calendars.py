"""Calendar systems: Gregorian, and Hijri (Umm al-Qura, civil, tabular, announced)."""

from __future__ import annotations

from datetime import date

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.base import Adapter
from kazmax.ports.scheduling import CalendarDate, CalendarSystemPort


class GregorianCalendar(Adapter, CalendarSystemPort):
    """Gregorian calendar. Stub: every method raises NotWired.

    The proleptic Gregorian calendar of the standard library.
    """

    option_id = "schedule.calendar.gregorian"

    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        self._not_wired()

    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        self._not_wired()

    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        self._not_wired()

    async def month_names(self, ctx: Context) -> list[Bilingual]:
        self._not_wired()

    async def supported_range(self) -> tuple[date, date]:
        self._not_wired()


class UmmAlQuraCalendar(Adapter, CalendarSystemPort):
    """Hijri calendar (Umm al-Qura). Stub: every method raises NotWired.

    The Umm al-Qura tables (1343-1500 AH) through hijridate or ummalqura; outside the tables it refuses
    rather than guesses.
    """

    option_id = "schedule.calendar.umm_al_qura"

    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        self._not_wired()

    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        self._not_wired()

    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        self._not_wired()

    async def month_names(self, ctx: Context) -> list[Bilingual]:
        self._not_wired()

    async def supported_range(self) -> tuple[date, date]:
        self._not_wired()


class CivilHijriCalendar(Adapter, CalendarSystemPort):
    """Hijri calendar (arithmetic, civil epoch). Stub: every method raises NotWired.

    The arithmetic Islamic calendar with the civil (Friday) epoch, CLDR islamic-civil: a 30-year leap
    cycle computed with no tables.
    """

    option_id = "schedule.calendar.hijri_civil"

    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        self._not_wired()

    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        self._not_wired()

    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        self._not_wired()

    async def month_names(self, ctx: Context) -> list[Bilingual]:
        self._not_wired()

    async def supported_range(self) -> tuple[date, date]:
        self._not_wired()


class TabularHijriCalendar(Adapter, CalendarSystemPort):
    """Hijri calendar (arithmetic, astronomical epoch). Stub: every method raises NotWired.

    The arithmetic Islamic calendar with the astronomical (Thursday) epoch, CLDR islamic-tbla; for dates
    outside the Umm al-Qura range.
    """

    option_id = "schedule.calendar.hijri_tabular"

    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        self._not_wired()

    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        self._not_wired()

    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        self._not_wired()

    async def month_names(self, ctx: Context) -> list[Bilingual]:
        self._not_wired()

    async def supported_range(self) -> tuple[date, date]:
        self._not_wired()


class AnnouncedHijriCalendar(Adapter, CalendarSystemPort):
    """Hijri calendar as announced (moon sighting). Stub: every method raises NotWired.

    Month starts as each country announces them after moon sighting, entered or confirmed in
    calendar_days; an unconfirmed month falls back to Umm al-Qura and is marked provisional.
    """

    option_id = "schedule.calendar.hijri_announced"

    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        self._not_wired()

    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        self._not_wired()

    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        self._not_wired()

    async def month_names(self, ctx: Context) -> list[Bilingual]:
        self._not_wired()

    async def supported_range(self) -> tuple[date, date]:
        self._not_wired()
