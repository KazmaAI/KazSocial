"""Lookups that only X has. Stubs: each method raises NotWired."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class XUserLookupTool(Adapter, ToolPort):
    """Look up an account on X by id or username. Stub."""

    option_id = "x.tool.user_lookup"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class XPostLookupTool(Adapter, ToolPort):
    """Look up one post on X by id. Stub."""

    option_id = "x.tool.post_lookup"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class XSearchTool(Adapter, ToolPort):
    """Search X. Stub. Searching this organisation's own posts is conversations.tool.search_posts."""

    option_id = "x.tool.search"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
