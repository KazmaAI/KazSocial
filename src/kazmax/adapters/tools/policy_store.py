"""Tool policies and MCP servers in Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.ids import WorkspaceId
from kazmax.kernel.base import Adapter
from kazmax.ports.tools import McpServerConfig, McpServerId, ToolPolicy, ToolPolicyStorePort


class PostgresToolPolicyStore(Adapter, ToolPolicyStorePort):
    """Tool policies in Postgres. Stub: every method raises NotWired.

    tool_policies (and MCP server connections), through the platform's DatabasePort.
    """

    option_id = "tool.policy_store.postgres"

    async def tool_policies(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ToolPolicy, ...]:
        self._not_wired()

    async def save_tool_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        self._not_wired()

    async def remove_tool_policy(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None
    ) -> None:
        self._not_wired()

    async def mcp_servers(self, ctx: Context) -> tuple[McpServerConfig, ...]:
        self._not_wired()

    async def save_mcp_server(self, ctx: Context, server: McpServerConfig) -> McpServerId:
        self._not_wired()

    async def remove_mcp_server(self, ctx: Context, server_id: McpServerId) -> None:
        self._not_wired()
