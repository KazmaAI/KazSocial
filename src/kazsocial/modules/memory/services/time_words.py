"""The time a question asks about, from its time words in English and Arabic, with no model."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kazsocial.kernel.text import fold
from kazsocial.modules.memory.ports import TimeWindow

_MONTHS = (
    ("january", "يناير"), ("february", "فبراير"), ("march", "مارس"), ("april", "أبريل"),
    ("may", "مايو"), ("june", "يونيو"), ("july", "يوليو"), ("august", "أغسطس"),
    ("september", "سبتمبر"), ("october", "أكتوبر"), ("november", "نوفمبر"),
    ("december", "ديسمبر"),
)
_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
_UNITS = {
    "يوم": 1, "ايام": 1, "أيام": 1, "يومين": 1, "اسبوع": 7, "أسبوع": 7, "أسابيع": 7,
    "أسبوعين": 7, "شهر": 30, "أشهر": 30, "شهور": 30, "شهرين": 30, "سنة": 365, "سنوات": 365,
    "سنتين": 365,
}


def _any(*phrases: str) -> re.Pattern[str]:
    return re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(fold(p)) for p in phrases) + r")(?!\w)")


_TODAY = _any("today", "اليوم")
_YESTERDAY = _any("yesterday", "أمس", "بالأمس", "البارحة")
_LAST_WEEK = _any("last week", "الأسبوع الماضي", "الأسبوع الفائت")
_THIS_WEEK = _any("this week", "هذا الأسبوع")
_LAST_MONTH = _any("last month", "الشهر الماضي", "الشهر الفائت")
_THIS_MONTH = _any("this month", "هذا الشهر")
_LAST_YEAR = _any("last year", "السنة الماضية", "العام الماضي")
_AGO = re.compile(r"(?<!\w)(\d+) (day|week|month|year)s? ago(?!\w)")
_BEFORE = re.compile(
    r"(?<!\w)" + fold("قبل") + r" (\d+ )?("
    + "|".join(sorted((fold(unit) for unit in _UNITS), key=len, reverse=True)) + r")(?!\w)")
_UNIT_DAYS = {fold(unit): days for unit, days in _UNITS.items()}
_PAIRS = {fold(unit) for unit in ("يومين", "أسبوعين", "شهرين", "سنتين")}


def time_window(question: str, now: datetime, time_zone: str) -> TimeWindow | None:
    """The window *question* asks about, or None when it names no time."""
    try:
        zone = ZoneInfo(time_zone)
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    local = now.astimezone(zone)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    text = fold(question)

    def window(start: datetime, end: datetime, found: str) -> TimeWindow:
        return TimeWindow(start, min(end, local), found)

    ago = _AGO.search(text)
    if ago:
        return _around(window, day, int(ago[1]), _DAYS[ago[2]], ago[0])
    before = _BEFORE.search(text)
    if before:
        count = int(before[1]) if before[1] else (2 if before[2] in _PAIRS else 1)
        return _around(window, day, count, _UNIT_DAYS[before[2]], before[0])
    first = day.replace(day=1)
    for pattern, start, end in (
        (_YESTERDAY, day - timedelta(days=1), day),
        (_TODAY, day, local),
        (_LAST_WEEK, day - timedelta(days=7), day),
        (_THIS_WEEK, day - timedelta(days=6), local),
        (_LAST_MONTH, (first - timedelta(days=1)).replace(day=1), first),
        (_THIS_MONTH, first, local),
        (_LAST_YEAR, first.replace(year=day.year - 1, month=1), first.replace(month=1)),
    ):
        match = pattern.search(text)
        if match:
            return window(start, end, match[0])
    for number, (english, arabic) in enumerate(_MONTHS, start=1):
        match = re.search(rf"(?<!\w)(?:in {english}|{fold('في')} {fold(arabic)})(?!\w)", text)
        if match:
            year = day.year if number <= day.month else day.year - 1
            start = first.replace(year=year, month=number)
            end = first.replace(year=year + number // 12, month=number % 12 + 1)
            return window(start, end, match[0])
    return None


def _around(window, day: datetime, count: int, size: int, found: str) -> TimeWindow | None:
    """The day, week, month or year that lies *count* of them back."""
    if count > 1000:
        return None
    start = day - timedelta(days=count * size)
    return window(start, start + timedelta(days=size), found)
