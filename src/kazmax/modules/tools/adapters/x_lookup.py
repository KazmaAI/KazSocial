"""Reading X for the agent.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class XUserLookupTool(Adapter, ToolPort):
    """Look up an X account. Stub: every method raises NotWired.

    The X area's XApiPort (users lookup by id or username), counted in the quota ledger. Tier: safe.
    """

    option_id = "tool.x.user_lookup"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class XPostLookupTool(Adapter, ToolPort):
    """Look up a post on X. Stub: every method raises NotWired.

    The X area's XApiPort (posts lookup by id). Tier: safe.
    """

    option_id = "tool.x.post_lookup"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class XSearchTool(Adapter, ToolPort):
    """Search posts on X. Stub: every method raises NotWired.

    The X area's XApiPort (recent search; full-archive search when the plan allows). Tier: gated.
    """

    option_id = "tool.x.search"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class XConversationTool(Adapter, ToolPort):
    """Read a conversation on X. Stub: every method raises NotWired.

    The X area's conversation reader; port from Kazma's x_api/conversation_pack.py. Tier: safe.
    """

    option_id = "tool.x.conversation"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
