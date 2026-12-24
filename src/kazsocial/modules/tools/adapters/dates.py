"""Hijri and Gregorian dates.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import date

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.jobs.ports import CalendarDate, CalendarSystem
from kazsocial.modules.tools.ports import HijriCalendarPort, ToolCall, ToolPort, ToolResult, ToolSpec


class HijriDateTool(Adapter, ToolPort, HijriCalendarPort):
    """Hijri and Gregorian dates. Stub: every method raises NotWired.

    The Umm al-Qura tables (hijridate / ummalqura packages) and the tabular calendar; today's date
    in the tenant's time zone in both calendars. Tier: safe.
    """

    option_id = "tool.dates.hijri"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def to_hijri(self, ctx: Context, day: date, system: CalendarSystem) -> CalendarDate:
        self._not_wired()

    async def to_gregorian(self, ctx: Context, day: CalendarDate) -> date:
        self._not_wired()

    async def month_length(self, ctx: Context, year: int, month: int, system: CalendarSystem) -> int:
        self._not_wired()
