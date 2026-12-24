"""The audience memory tool.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class MemoryRecallTool(Adapter, ToolPort):
    """Audience memory recall. Stub: every method raises NotWired.

    Wraps memory's MemoryRecallService (given by wiring) for the person in the conversation only;
    results are fenced as memory. Tier: safe.
    """

    option_id = "tool.memory_recall"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
