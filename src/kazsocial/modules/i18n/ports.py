"""Languages: the contract other modules use.

The message catalogue, plural categories (Arabic has six), Western and Arabic-Indic digits, Gregorian
and Hijri dates, which language a person reads, and safe mixed-direction text. The work lives in
``services``; this file is what other modules may import (docs/08-modules.md).
"""

from __future__ import annotations

from kazsocial.modules.i18n.services.bidi import isolate, strip_controls
from kazsocial.modules.i18n.services.calendars import (
    GREGORIAN_MONTHS,
    HIJRI_MONTHS,
    HijriDate,
    WEEKDAYS,
    WEEKEND_BY_COUNTRY,
    format_date,
    format_relative,
    from_hijri,
    to_hijri,
)
from kazsocial.modules.i18n.services.catalog import MESSAGES, PLURALS, export_catalogue, message
from kazsocial.modules.i18n.services.locales import FUTURE_LOCALES, FutureLocale, FutureLocales, L, RTL
from kazsocial.modules.i18n.services.negotiation import negotiate, parse_accept_language
from kazsocial.modules.i18n.services.numerals import DIGITS, format_number, to_numerals, to_western
from kazsocial.modules.i18n.services.plurals import (
    CATEGORIES,
    PluralCategory,
    PluralText,
    arabic,
    english,
    plural_category,
)

__all__ = [
    "CATEGORIES",
    "DIGITS",
    "FUTURE_LOCALES",
    "FutureLocale",
    "FutureLocales",
    "GREGORIAN_MONTHS",
    "HIJRI_MONTHS",
    "HijriDate",
    "L",
    "MESSAGES",
    "PLURALS",
    "PluralCategory",
    "PluralText",
    "RTL",
    "WEEKDAYS",
    "WEEKEND_BY_COUNTRY",
    "arabic",
    "english",
    "export_catalogue",
    "format_date",
    "format_number",
    "format_relative",
    "from_hijri",
    "isolate",
    "message",
    "negotiate",
    "parse_accept_language",
    "plural_category",
    "strip_controls",
    "to_hijri",
    "to_numerals",
    "to_western",
]
