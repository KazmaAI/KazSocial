"""Digits: Western (0-9) or Arabic-Indic (٠-٩), as each member chooses.

Comparing text folds digits in :func:`kazsocial.kernel.text.fold`; this module
only writes and reads numbers for people. The numbering systems are
:class:`kazsocial.kernel.i18n.NumeralSystem`, whose values are CLDR ids.
"""

from __future__ import annotations

from decimal import Decimal

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale, NumeralSystem

#: Digits by numbering system.
DIGITS: dict[NumeralSystem, str] = {
    NumeralSystem.LATIN: "0123456789",
    NumeralSystem.ARABIC_INDIC: "٠١٢٣٤٥٦٧٨٩",
    NumeralSystem.EXTENDED_ARABIC_INDIC: "۰۱۲۳۴۵۶۷۸۹",
}

_TO_WESTERN = {ord(ch): str(i) for digits in DIGITS.values() for i, ch in enumerate(digits)}


def to_numerals(text: str, system: NumeralSystem) -> str:
    """*text* with every digit written in *system*."""
    target = DIGITS[system]
    western = text.translate(_TO_WESTERN)
    return western.translate({ord(str(i)): target[i] for i in range(10)})


def to_western(text: str) -> str:
    """*text* with every digit in any supported system written as 0-9 (for reading what people type)."""
    return text.translate(_TO_WESTERN)


async def format_number(value: int | float | Decimal, locale: Locale, system: NumeralSystem) -> str:
    """A number with the grouping and decimal marks of *locale* (``٬`` and ``٫`` in Arabic) in *system*."""
    not_wired("i18n.numerals.format")
