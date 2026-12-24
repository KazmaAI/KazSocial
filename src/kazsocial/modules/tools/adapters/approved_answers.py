"""The approved answers tool.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class ApprovedAnswersTool(Adapter, ToolPort):
    """Approved answers. Stub: every method raises NotWired.

    Finds the approved answer for a question in the asker's language. Tier: safe.
    """

    option_id = "tool.approved_answers"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
