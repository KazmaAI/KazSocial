"""Moderation policies: which checks run at each stage, and what each finding does."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.moderation.ports import (
    CheckResult,
    ModerationPolicy,
    ModerationPolicyId,
    ModerationResultId,
    ModerationStage,
    ModerationStorePort,
    ModerationVerdict,
)
from kazsocial.modules.conversations.ports import ConnectedAccountId


class ModerationPolicyService:
    """Holds the policies and turns check results into one verdict."""

    def __init__(self, store: ModerationStorePort) -> None:
        self._store = store

    async def policy_for(
        self, ctx: Context, stage: ModerationStage, account_id: ConnectedAccountId | None
    ) -> ModerationPolicy:
        """The policy of a stage: the account's own, else the workspace's, else the tenant's."""
        not_wired("moderation.policies")

    async def save_policy(self, ctx: Context, policy: ModerationPolicy) -> ModerationPolicyId:
        """Add or change a policy."""
        not_wired("moderation.policies.save")

    async def decide(
        self, ctx: Context, policy: ModerationPolicy, results: tuple[CheckResult, ...]
    ) -> ModerationVerdict:
        """One verdict from many results: the strictest action wins. The only function that decides it."""
        not_wired("moderation.policies.decide")

    async def override(self, ctx: Context, result_id: ModerationResultId, by: MemberId, note: str) -> None:
        """A person overrides a verdict; the override is kept and audited."""
        not_wired("moderation.overrides")
