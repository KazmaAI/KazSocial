"""Calendars: Gregorian and Hijri dates, month and day names, and weekends by country.

The calendars are :class:`kazsocial.kernel.i18n.CalendarSystem`: Gregorian, Umm
al-Qura (Saudi Arabia's official tables), the arithmetic calendar with the
civil or the astronomical epoch, and dates as announced after moon sighting
(entered or confirmed per country in the scheduling area's ``calendar_days``).
Their values are KazSocial's own, as stored; ``CalendarSystem.cldr`` gives the
CLDR id a formatter needs. Digits are :class:`kazsocial.kernel.i18n.NumeralSystem`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.i18n import CalendarSystem, Locale, NumeralSystem


@dataclass(frozen=True, slots=True)
class HijriDate:
    year: int
    month: int  # 1 Muharram ... 12 Dhu al-Hijjah
    day: int


#: Hijri month names, from Muharram.
HIJRI_MONTHS: tuple[B, ...] = (
    B("Muharram", "محرّم"),
    B("Safar", "صفر"),
    B("Rabi al-Awwal", "ربيع الأول"),
    B("Rabi al-Thani", "ربيع الآخر"),
    B("Jumada al-Ula", "جمادى الأولى"),
    B("Jumada al-Akhirah", "جمادى الآخرة"),
    B("Rajab", "رجب"),
    B("Shaban", "شعبان"),
    B("Ramadan", "رمضان"),
    B("Shawwal", "شوّال"),
    B("Dhu al-Qadah", "ذو القعدة"),
    B("Dhu al-Hijjah", "ذو الحجة"),
)

#: Gregorian month names as used in the Gulf, from January.
GREGORIAN_MONTHS: tuple[B, ...] = (
    B("January", "يناير"),
    B("February", "فبراير"),
    B("March", "مارس"),
    B("April", "أبريل"),
    B("May", "مايو"),
    B("June", "يونيو"),
    B("July", "يوليو"),
    B("August", "أغسطس"),
    B("September", "سبتمبر"),
    B("October", "أكتوبر"),
    B("November", "نوفمبر"),
    B("December", "ديسمبر"),
)

#: Weekday names, ISO order from Monday.
WEEKDAYS: tuple[B, ...] = (
    B("Monday", "الاثنين"),
    B("Tuesday", "الثلاثاء"),
    B("Wednesday", "الأربعاء"),
    B("Thursday", "الخميس"),
    B("Friday", "الجمعة"),
    B("Saturday", "السبت"),
    B("Sunday", "الأحد"),
)

#: The weekend by country (ISO 3166 code to ISO weekdays), for posting schedules and SLAs.
WEEKEND_BY_COUNTRY: dict[str, frozenset[int]] = {
    "KW": frozenset({5, 6}),
    "SA": frozenset({5, 6}),
    "QA": frozenset({5, 6}),
    "BH": frozenset({5, 6}),
    "OM": frozenset({5, 6}),
    "AE": frozenset({6, 7}),  # Saturday and Sunday since 2022
    "EG": frozenset({5, 6}),
    "JO": frozenset({5, 6}),
    "GB": frozenset({6, 7}),
    "US": frozenset({6, 7}),
}


async def to_hijri(day: date, system: CalendarSystem) -> HijriDate:
    """The Hijri date of a Gregorian *day* in a Hijri *system* (announced dates read ``calendar_days``)."""
    not_wired("i18n.calendar.hijri")


async def from_hijri(hijri: HijriDate, system: CalendarSystem) -> date:
    """The Gregorian date of a Hijri date."""
    not_wired("i18n.calendar.hijri")


async def format_date(
    moment: date | datetime,
    locale: Locale,
    calendar: CalendarSystem,
    numerals: NumeralSystem,
    time_zone: str = "UTC",
    second_calendar: CalendarSystem | None = None,
) -> str:
    """A date (and time) as a member reads it: calendar, digits, language and time zone."""
    not_wired("i18n.dates.format")


async def format_relative(moment: datetime, now: datetime, locale: Locale, numerals: NumeralSystem) -> str:
    """How long ago, as "5 minutes ago" or "منذ ٥ دقائق", with the right plural form."""
    not_wired("i18n.dates.relative")
