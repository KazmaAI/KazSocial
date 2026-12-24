"""Languages: English and Arabic are equals (docs/03-lessons.md, lesson 5).

Every text a person reads exists in both languages. :class:`Bilingual`
refuses to exist without both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

_ARABIC_LETTER = re.compile("[ء-ي]")


class Locale(StrEnum):
    """The languages KazSocial speaks. Adding one is an option, never a core change."""

    EN = "en"
    AR = "ar"


class Direction(StrEnum):
    LTR = "ltr"
    RTL = "rtl"


def direction_of(locale: Locale) -> Direction:
    """The writing direction of *locale*."""
    return Direction.RTL if locale is Locale.AR else Direction.LTR


class NumeralSystem(StrEnum):
    """Which digits numbers are written with. Values are CLDR numbering-system ids."""

    LATIN = "latn"  # 0123456789
    ARABIC_INDIC = "arab"  # ٠١٢٣٤٥٦٧٨٩
    EXTENDED_ARABIC_INDIC = "arabext"  # ۰۱۲۳۴۵۶۷۸۹, for Persian and Urdu


class CalendarSystem(StrEnum):
    """The calendars dates are shown and scheduled in: the one list for every area.

    Values are KazSocial's own (they are stored in the database); :attr:`cldr`
    gives the CLDR calendar id for formatting.
    """

    GREGORIAN = "gregorian"
    #: The Umm al-Qura calendar (Saudi Arabia's official tables).
    HIJRI_UMM_AL_QURA = "hijri_umm_al_qura"
    #: The arithmetic Hijri calendar, civil epoch.
    HIJRI_CIVIL = "hijri_civil"
    #: The arithmetic Hijri calendar, astronomical epoch.
    HIJRI_TABULAR = "hijri_tabular"
    #: Dates as announced after moon sighting, entered or confirmed per country.
    HIJRI_ANNOUNCED = "hijri_announced"

    @property
    def cldr(self) -> str:
        """The CLDR calendar id. Announced dates have none; ``islamic`` names them."""
        return _CLDR_CALENDARS[self]


_CLDR_CALENDARS: dict[CalendarSystem, str] = {
    CalendarSystem.GREGORIAN: "gregory",
    CalendarSystem.HIJRI_UMM_AL_QURA: "islamic-umalqura",
    CalendarSystem.HIJRI_CIVIL: "islamic-civil",
    CalendarSystem.HIJRI_TABULAR: "islamic-tbla",
    CalendarSystem.HIJRI_ANNOUNCED: "islamic",
}


@dataclass(frozen=True, slots=True)
class Bilingual:
    """A text in English and Arabic."""

    en: str
    ar: str

    def __post_init__(self) -> None:
        if not self.en.strip():
            raise ValueError("The English text is empty.")
        if not _ARABIC_LETTER.search(self.ar):
            raise ValueError(f"The Arabic text for {self.en!r} has no Arabic letter.")

    def text(self, locale: Locale) -> str:
        """The text in *locale*."""
        return self.ar if locale is Locale.AR else self.en
