"""Sources of religious, national and custom occasions.

A class that is not wired raises ``NotWired`` with its option id.
"""

from __future__ import annotations

from datetime import date, timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.behaviour import hijri
from kazsocial.modules.behaviour.ports import Occasion, OccasionKind, OccasionSourcePort

#: Kind, month, first day, days (0: the whole month), English, Arabic.
_ISLAMIC = (
    (OccasionKind.HIJRI_NEW_YEAR, 1, 1, 1, "Hijri New Year", "رأس السنة الهجرية"),
    (OccasionKind.RAMADAN, 9, 1, 0, "Ramadan", "شهر رمضان"),
    (OccasionKind.EID_AL_FITR, 10, 1, 3, "Eid al-Fitr", "عيد الفطر"),
    (OccasionKind.DAY_OF_ARAFAH, 12, 9, 1, "Day of Arafah", "يوم عرفة"),
    (OccasionKind.EID_AL_ADHA, 12, 10, 4, "Eid al-Adha", "عيد الأضحى"),
)
_EXPECTED = Bilingual("Expected date; confirm after the announcement.",
                      "تاريخ متوقع؛ يؤكد بعد الإعلان.")


class IslamicOccasions(Adapter, OccasionSourcePort):
    """Ramadan, the Eids, the Day of Arafah and the Hijri New Year, from the tabular calendar.

    Every date is an expectation, ``confirmed=False``: the months begin on a
    sighting, and staff write down the announced dates.
    """

    option_id = "behaviour.occasions.islamic"

    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        found = []
        for year in range(hijri.year_of(start) - 1, hijri.year_of(end) + 1):
            for kind, month, first, days, en, ar in _ISLAMIC:
                begins = hijri.to_date(year, month, first)
                last = (hijri.to_date(year, month + 1, 1) - timedelta(days=1) if days == 0
                        else begins + timedelta(days=days - 1))
                if begins <= end and last >= start:
                    found.append(Occasion(
                        kind, Bilingual(en, ar), begins, last, country=country,
                        tone_note=_EXPECTED, confirmed=False))
        return tuple(sorted(found, key=lambda o: o.start))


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
