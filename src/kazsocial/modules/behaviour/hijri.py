"""The tabular Hijri calendar: arithmetic only, with the standard library.

It agrees with the announced calendar within a day or two. Months begin on a
sighting, so every date from here is an expectation until staff confirm it.
"""

from __future__ import annotations

from datetime import date

#: The day number before 1 Muharram 1, civil epoch.
_EPOCH = 1948439
#: A Julian day number less a Python ordinal.
_ORDINAL = 1721425


def to_date(year: int, month: int, day: int) -> date:
    """The Gregorian date of a tabular Hijri date."""
    number = day + (59 * (month - 1) + 1) // 2 + (year - 1) * 354 + (3 + 11 * year) // 30 + _EPOCH
    return date.fromordinal(number - _ORDINAL)


def year_of(day: date) -> int:
    """The Hijri year *day* falls in."""
    return (30 * (day.toordinal() + _ORDINAL - _EPOCH - 1) + 10646) // 10631
