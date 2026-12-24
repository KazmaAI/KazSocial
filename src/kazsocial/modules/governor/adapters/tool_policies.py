"""Tool policies in Postgres."""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.governor.ports import ToolPolicy, ToolPolicyStorePort


class PostgresToolPolicyStore(Adapter, ToolPolicyStorePort):
    """Tool policies in Postgres (``tool_policies``). Stub: every method raises NotWired."""

    option_id = "governor.tool_policies.postgres"

    async def tool_policies(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ToolPolicy, ...]:
        self._not_wired()

    async def save_tool_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        self._not_wired()

    async def remove_tool_policy(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None
    ) -> None:
        self._not_wired()
