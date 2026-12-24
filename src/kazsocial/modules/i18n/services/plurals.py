"""Plural categories (Unicode CLDR): English has two, Arabic six.

Arabic: ``zero`` (0), ``one`` (1), ``two`` (2), ``few`` (3 to 10, and 103 to
110...), ``many`` (11 to 99, and 111 to 199...), ``other`` (100, 101, 102,
fractions...). A count is never glued to a fixed word: "3 دقائق" but
"11 دقيقة", "دقيقتان" for two.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from kazsocial.kernel.i18n import Locale


class PluralCategory(StrEnum):
    ZERO = "zero"
    ONE = "one"
    TWO = "two"
    FEW = "few"
    MANY = "many"
    OTHER = "other"


#: The categories each language uses.
CATEGORIES: dict[Locale, frozenset[PluralCategory]] = {
    Locale.EN: frozenset({PluralCategory.ONE, PluralCategory.OTHER}),
    Locale.AR: frozenset(PluralCategory),
}


def plural_category(n: int | float, locale: Locale) -> PluralCategory:
    """The CLDR plural category of *n* in *locale*."""
    value = abs(n)
    integral = float(value).is_integer()
    if locale is Locale.AR:
        if not integral:
            return PluralCategory.OTHER
        i = int(value)
        mod100 = i % 100
        if i == 0:
            return PluralCategory.ZERO
        if i == 1:
            return PluralCategory.ONE
        if i == 2:
            return PluralCategory.TWO
        if 3 <= mod100 <= 10:
            return PluralCategory.FEW
        if 11 <= mod100 <= 99:
            return PluralCategory.MANY
        return PluralCategory.OTHER
    if isinstance(n, int) and value == 1:
        return PluralCategory.ONE
    return PluralCategory.OTHER


@dataclass(frozen=True, slots=True)
class PluralText:
    """A message with a form per plural category, in both languages; ``{n}`` is the count."""

    en: Mapping[PluralCategory, str]
    ar: Mapping[PluralCategory, str]

    def __post_init__(self) -> None:
        for locale, forms in ((Locale.EN, self.en), (Locale.AR, self.ar)):
            missing = CATEGORIES[locale] - set(forms)
            if missing:
                raise ValueError(f"{locale.value} plural text lacks {sorted(missing)}")

    def text(self, n: int | float, locale: Locale) -> str:
        """The form for *n* in *locale*, with ``{n}`` left for the caller to fill in its numerals."""
        forms = self.ar if locale is Locale.AR else self.en
        return forms[plural_category(n, locale)]


def arabic(zero: str, one: str, two: str, few: str, many: str, other: str) -> dict[PluralCategory, str]:
    """The six Arabic forms, in CLDR order."""
    c = PluralCategory
    return {c.ZERO: zero, c.ONE: one, c.TWO: two, c.FEW: few, c.MANY: many, c.OTHER: other}


def english(one: str, other: str) -> dict[PluralCategory, str]:
    """The two English forms."""
    return {PluralCategory.ONE: one, PluralCategory.OTHER: other}
