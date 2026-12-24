"""Arithmetic.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class CalculatorTool(Adapter, ToolPort):
    """Calculator. Stub: every method raises NotWired.

    Safe arithmetic on numbers and dates (an expression parser, never eval). Tier: safe.
    """

    option_id = "tool.calculator"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
