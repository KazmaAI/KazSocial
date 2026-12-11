"""Approval policies: saving, simulating and starting from templates."""

from __future__ import annotations

from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.conversations.ports import ConnectedAccountId
from kazmax.modules.governor.ports import ApprovalPolicy, ApprovalPolicyId, ApprovalStore, RiskLevel


class ApprovalPolicyService:
    """Keeps the organisation's approval policies."""

    def __init__(self, store: ApprovalStore) -> None:
        self.store = store

    async def save_policy(self, ctx: Context, policy: ApprovalPolicy) -> ApprovalPolicy:
        """Create or change a policy; a change is itself approved when a policy covers policy changes."""
        not_wired("approvals.policies")

    async def delete_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> None:
        """Delete a policy; actions it covered fall to the next matching one, or to the default."""
        not_wired("approvals.policies")

    async def simulate(
        self, ctx: Context, action: str, account_id: ConnectedAccountId | None, risk: RiskLevel
    ) -> tuple[ApprovalPolicy, ...]:
        """Which policies would apply to an action, and who would be asked, without asking anyone."""
        not_wired("approvals.policy.simulate")

    async def templates(self, ctx: Context) -> tuple[ApprovalPolicy, ...]:
        """Ready-made policies (an individual, a company team, a ministry's two-step chain)."""
        not_wired("approvals.policy.templates")

    async def apply_template(self, ctx: Context, template_key: str) -> tuple[ApprovalPolicy, ...]:
        """Start from a ready-made set of policies."""
        not_wired("approvals.policy.templates")
