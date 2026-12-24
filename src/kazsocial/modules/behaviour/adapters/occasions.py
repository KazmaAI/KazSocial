"""Sources of religious, national and custom occasions.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import date

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.behaviour.ports import Occasion, OccasionSourcePort


class IslamicOccasions(Adapter, OccasionSourcePort):
    """Islamic occasions. Stub: every method raises NotWired.

    Ramadan, the Eids, the Day of Arafah and the Hijri New Year from the Hijri calendar, corrected
    by the dates the authorities announce.
    """

    option_id = "behaviour.occasions.islamic"

    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        self._not_wired()


class CalendarTableOccasions(Adapter, OccasionSourcePort):
    """The organisation's calendars. Stub: every method raises NotWired.

    The scheduling area's calendars and calendar_days tables (holidays, national days, mourning).
    """

    option_id = "behaviour.occasions.calendars"

    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        self._not_wired()


class NagerDateOccasions(Adapter, OccasionSourcePort):
    """Public holidays: Nager.Date. Stub: every method raises NotWired.

    The Nager.Date public holiday API, self-hostable.
    """

    option_id = "behaviour.occasions.nager_date"

    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        self._not_wired()


class CalendarificOccasions(Adapter, OccasionSourcePort):
    """Public holidays: Calendarific. Stub: every method raises NotWired.

    The Calendarific holidays API.
    """

    option_id = "behaviour.occasions.calendarific"

    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        self._not_wired()
