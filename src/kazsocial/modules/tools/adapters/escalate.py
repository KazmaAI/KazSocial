"""Handing a conversation to a person.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class EscalateTool(Adapter, ToolPort):
    """Hand to a person. Stub: every method raises NotWired.

    Raises an escalation through kazsocial.modules.governor.services.escalation (given by wiring). Tier: safe.
    """

    option_id = "tool.escalate"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
