"""Moderation policies: which checks run at each stage, and what each finding does."""

from __future__ import annotations

from dataclasses import replace
from typing import Final
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.moderation.ports import (
    ENUM_TITLES,
    Check,
    CheckResult,
    CheckRule,
    ModerationAction,
    ModerationPolicy,
    ModerationPolicyId,
    ModerationResultId,
    ModerationStage,
    ModerationStorePort,
    ModerationVerdict,
)
from kazsocial.modules.conversations.ports import ConnectedAccountId

#: The id of the policy that stands for "no policy is set". It is never stored.
NO_POLICY: Final[ModerationPolicyId] = ModerationPolicyId(UUID(int=0))

#: From the least strict to the strictest.
STRICTNESS: Final[tuple[ModerationAction, ...]] = (
    ModerationAction.ALLOW, ModerationAction.FLAG, ModerationAction.REWRITE,
    ModerationAction.REQUIRE_APPROVAL, ModerationAction.IGNORE, ModerationAction.BLOCK,
    ModerationAction.ESCALATE,
)


def stricter(
    first: ModerationAction, second: ModerationAction,
    stage: ModerationStage = ModerationStage.INCOMING,
) -> ModerationAction:
    """The stricter of two. Incoming, a call for a person beats all. What goes
    out stays refused when anything refuses it."""
    if stage is not ModerationStage.INCOMING and ModerationAction.BLOCK in (first, second):
        return ModerationAction.BLOCK
    return max(first, second, key=STRICTNESS.index)


class ModerationPolicyService:
    """Holds the policies and turns check results into one verdict."""

    def __init__(self, store: ModerationStorePort) -> None:
        self._store = store

    async def policy_for(
        self, ctx: Context, stage: ModerationStage, account_id: ConnectedAccountId | None
    ) -> ModerationPolicy:
        """The policy of a stage: the account's own, else the workspace's, else the tenant's.

        Several at the same level count together. A policy's languages do not
        narrow it here: more rules is the stricter reading. None set: a policy
        with no rules.
        """
        found = await self._store.policies(ctx, stage)
        levels = (
            [p for p in found if account_id is not None and p.account_id == account_id],
            [p for p in found if p.account_id is None and ctx.workspace_id is not None
             and p.workspace_id == ctx.workspace_id],
            [p for p in found if p.account_id is None and p.workspace_id is None],
        )
        for level in levels:
            if level:
                return replace(level[0], rules=tuple(rule for p in level for rule in p.rules))
        return ModerationPolicy(NO_POLICY, stage, ())

    async def save_policy(self, ctx: Context, policy: ModerationPolicy) -> ModerationPolicyId:
        """Add or change a policy."""
        ctx.require("moderation.manage")
        return await self._store.save_policy(ctx, policy)

    async def delete_policy(self, ctx: Context, policy_id: ModerationPolicyId) -> None:
        """Remove a check policy. The floors are not policies and stay."""
        ctx.require("moderation.manage")
        await self._store.delete_policy(ctx, policy_id)

    async def decide(
        self, ctx: Context, policy: ModerationPolicy, results: tuple[CheckResult, ...]
    ) -> ModerationVerdict:
        """One verdict from many results: the strictest action wins. The only function that decides it.

        A rule whose check has no result could not be told: it holds for a
        person, and never passes.
        """
        action = ModerationAction.ALLOW
        reasons: list[Bilingual] = []
        for rule in policy.rules:
            scores = [
                item.score for item in results
                if item.check is rule.check and rule.provider_option in (None, item.provider)
            ]
            title = ENUM_TITLES[Check][rule.check]
            if not scores:
                held = (
                    ModerationAction.ESCALATE if rule.action is ModerationAction.ESCALATE
                    else ModerationAction.REQUIRE_APPROVAL
                )
                action = stricter(action, held, policy.stage)
                reasons.append(Bilingual(f"Could not tell: {title.en}", f"تعذّر الحكم: {title.ar}"))
            elif max(scores) >= rule.threshold:
                action = stricter(action, rule.action, policy.stage)
                reasons.append(title)
        return ModerationVerdict(
            action, results, None if policy.id == NO_POLICY else policy.id,
            tuple(dict.fromkeys(reasons)),
        )

    async def override(self, ctx: Context, result_id: ModerationResultId, by: MemberId, note: str) -> None:
        """A person overrides a verdict; the override is kept and audited."""
        not_wired("moderation.overrides")
