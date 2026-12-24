"""MCP server connections in Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import McpServerConfig, McpServerId, McpServerStorePort


class PostgresMcpServerStore(Adapter, McpServerStorePort):
    """MCP server connections in Postgres (``mcp_servers``). Stub: every method raises NotWired."""

    option_id = "tool.mcp_store.postgres"

    async def mcp_servers(self, ctx: Context) -> tuple[McpServerConfig, ...]:
        self._not_wired()

    async def save_mcp_server(self, ctx: Context, server: McpServerConfig) -> McpServerId:
        self._not_wired()

    async def remove_mcp_server(self, ctx: Context, server_id: McpServerId) -> None:
        self._not_wired()
