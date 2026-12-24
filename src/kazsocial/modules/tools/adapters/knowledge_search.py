"""The knowledge search tool.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class KnowledgeSearchTool(Adapter, ToolPort):
    """Knowledge search. Stub: every method raises NotWired.

    Wraps kazsocial.modules.knowledge.services.search (given by wiring); public and internal collections only,
    never restricted ones. Tier: safe.
    """

    option_id = "tool.knowledge_search"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
