"""Approval policies and tool policies. Saving a policy checks the registered id."""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.kinds import require_action, require_tool
from kazsocial.modules.governor.ports import (
    ApprovalPolicy,
    ApprovalPolicyId,
    ApprovalStore,
    RiskLevel,
    ToolPolicy,
    ToolPolicyStorePort,
)


class ApprovalPolicyService:
    """Keeps the organisation's approval policies."""

    def __init__(self, store: ApprovalStore, registries: object | None = None) -> None:
        self.store = store
        self._registries = registries

    async def save_policy(self, ctx: Context, policy: ApprovalPolicy) -> ApprovalPolicy:
        """Create or change a policy; a change is itself approved when a policy covers policy changes."""
        if isinstance(policy, ApprovalPolicy):
            for action_id in policy.action_types:
                require_action(self._registries, action_id)
        not_wired("approvals.policies")

    async def delete_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> None:
        """Delete a policy; actions it covered fall to the next matching one, or to the default."""
        not_wired("approvals.policies")

    async def simulate(
        self, ctx: Context, action: str, account_id: ConnectedAccountId | None, risk: RiskLevel
    ) -> tuple[ApprovalPolicy, ...]:
        """Which policies would apply to an action, and who would be asked, without asking anyone."""
        if isinstance(action, str):
            require_action(self._registries, action)
        not_wired("approvals.policy.simulate")

    async def templates(self, ctx: Context) -> tuple[ApprovalPolicy, ...]:
        """Ready-made policies (an individual, a company team, a ministry's two-step chain)."""
        not_wired("approvals.policy.templates")

    async def apply_template(self, ctx: Context, template_key: str) -> tuple[ApprovalPolicy, ...]:
        """Start from a ready-made set of policies."""
        not_wired("approvals.policy.templates")


class ToolPolicyService:
    """Whether a tool may run. The store is unwired. An unknown tool is refused first."""

    def __init__(self, store: ToolPolicyStorePort, registries: object | None = None) -> None:
        self.store = store
        self._registries = registries

    async def save(self, ctx: Context, policy: ToolPolicy) -> None:
        """Add or change a tool policy."""
        if isinstance(policy, ToolPolicy):
            require_tool(self._registries, policy.tool_name)
        not_wired("governor.tool_policies.postgres")

    async def remove(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None = None,
    ) -> None:
        """Remove a tool policy."""
        if isinstance(tool_name, str):
            require_tool(self._registries, tool_name)
        not_wired("governor.tool_policies.postgres")
