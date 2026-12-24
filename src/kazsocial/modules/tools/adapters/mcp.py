"""Model Context Protocol clients.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import ProviderHealth
from kazsocial.modules.tools.ports import (
    McpClientPort,
    McpPrompt,
    McpResource,
    McpServerConfig,
    McpTool,
    ToolResult,
)


class McpHttpClient(Adapter, McpClientPort):
    """MCP server over HTTP. Stub: every method raises NotWired.

    The MCP Streamable HTTP transport (the mcp package), through the pinned fetch; every tool of the
    server is gated until a policy says otherwise.
    """

    option_id = "tool.mcp.http"

    async def list_mcp_tools(self, ctx: Context, server: McpServerConfig) -> tuple[McpTool, ...]:
        self._not_wired()

    async def call_mcp_tool(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        self._not_wired()

    async def list_mcp_resources(self, ctx: Context, server: McpServerConfig) -> tuple[McpResource, ...]:
        self._not_wired()

    async def read_mcp_resource(self, ctx: Context, server: McpServerConfig, uri: str) -> str:
        self._not_wired()

    async def list_mcp_prompts(self, ctx: Context, server: McpServerConfig) -> tuple[McpPrompt, ...]:
        self._not_wired()

    async def get_mcp_prompt(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, str]
    ) -> str:
        self._not_wired()

    async def ping_mcp(self, ctx: Context, server: McpServerConfig) -> ProviderHealth:
        self._not_wired()


class McpSseClient(Adapter, McpClientPort):
    """MCP server over SSE (older). Stub: every method raises NotWired.

    The older HTTP+SSE MCP transport, for servers that have not moved.
    """

    option_id = "tool.mcp.sse"

    async def list_mcp_tools(self, ctx: Context, server: McpServerConfig) -> tuple[McpTool, ...]:
        self._not_wired()

    async def call_mcp_tool(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        self._not_wired()

    async def list_mcp_resources(self, ctx: Context, server: McpServerConfig) -> tuple[McpResource, ...]:
        self._not_wired()

    async def read_mcp_resource(self, ctx: Context, server: McpServerConfig, uri: str) -> str:
        self._not_wired()

    async def list_mcp_prompts(self, ctx: Context, server: McpServerConfig) -> tuple[McpPrompt, ...]:
        self._not_wired()

    async def get_mcp_prompt(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, str]
    ) -> str:
        self._not_wired()

    async def ping_mcp(self, ctx: Context, server: McpServerConfig) -> ProviderHealth:
        self._not_wired()


class McpStdioClient(Adapter, McpClientPort):
    """Local MCP server. Stub: every method raises NotWired.

    A local MCP server process over stdio, in the sandbox, with the tool child environment (no
    secrets inherited).
    """

    option_id = "tool.mcp.stdio"

    async def list_mcp_tools(self, ctx: Context, server: McpServerConfig) -> tuple[McpTool, ...]:
        self._not_wired()

    async def call_mcp_tool(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        self._not_wired()

    async def list_mcp_resources(self, ctx: Context, server: McpServerConfig) -> tuple[McpResource, ...]:
        self._not_wired()

    async def read_mcp_resource(self, ctx: Context, server: McpServerConfig, uri: str) -> str:
        self._not_wired()

    async def list_mcp_prompts(self, ctx: Context, server: McpServerConfig) -> tuple[McpPrompt, ...]:
        self._not_wired()

    async def get_mcp_prompt(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, str]
    ) -> str:
        self._not_wired()

    async def ping_mcp(self, ctx: Context, server: McpServerConfig) -> ProviderHealth:
        self._not_wired()
