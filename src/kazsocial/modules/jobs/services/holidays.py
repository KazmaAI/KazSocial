"""Country presets for holidays and weekends, the Gulf states first.

A preset says which weekend a country keeps, which calendars its holidays follow and which time zone it
uses. The holidays themselves come from a holiday source (``jobs.holidays.*``); holidays set by moon
sighting are estimates until an organisation confirms them.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.jobs.ports import CalendarSystem

_GREG_HIJRI = (CalendarSystem.GREGORIAN, CalendarSystem.HIJRI_ANNOUNCED)


@dataclass(frozen=True, slots=True)
class CountryHolidays:
    """One country's weekend, holiday calendars and time zone."""

    country: str  # ISO 3166-1 alpha-2
    name: B
    #: Weekend days, 0 is Monday.
    weekend: tuple[int, ...]
    timezone: str
    calendars: tuple[CalendarSystem, ...] = _GREG_HIJRI
    #: Whether Hijri holidays move with the announced moon sighting.
    moon_sighted: bool = True
    notes: str = ""


KUWAIT = CountryHolidays("KW", B("Kuwait", "الكويت"), (4, 5), "Asia/Kuwait")
SAUDI_ARABIA = CountryHolidays(
    "SA", B("Saudi Arabia", "المملكة العربية السعودية"), (4, 5), "Asia/Riyadh",
    (CalendarSystem.GREGORIAN, CalendarSystem.HIJRI_UMM_AL_QURA, CalendarSystem.HIJRI_ANNOUNCED),
    notes="Government dates follow Umm al-Qura; religious holidays follow the announced sighting.",
)
UNITED_ARAB_EMIRATES = CountryHolidays(
    "AE", B("United Arab Emirates", "الإمارات العربية المتحدة"), (5, 6), "Asia/Dubai",
    notes="Saturday and Sunday weekend for the federal government since 2022; Friday is a half day.",
)
QATAR = CountryHolidays("QA", B("Qatar", "قطر"), (4, 5), "Asia/Qatar")
BAHRAIN = CountryHolidays("BH", B("Bahrain", "البحرين"), (4, 5), "Asia/Bahrain")
OMAN = CountryHolidays("OM", B("Oman", "سلطنة عُمان"), (4, 5), "Asia/Muscat")

#: Every preset, by country code.
PRESETS: dict[str, CountryHolidays] = {
    p.country: p for p in (KUWAIT, SAUDI_ARABIA, UNITED_ARAB_EMIRATES, QATAR, BAHRAIN, OMAN)
}
