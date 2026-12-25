"""Subject policies: whether a subject is allowed, needs care, or is forbidden."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect, not_wired
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import PolicyStorePort, SubjectLevel, SubjectPolicy, SubjectPolicyId
from kazsocial.modules.models.ports import ChatModelPort


class SubjectPolicyService:
    """Finds the subjects of a text and decides by the strictest policy among them."""

    def __init__(self, store: PolicyStorePort, models: ChatModelPort) -> None:
        self._store = store
        self._models = models

    async def subjects_of(
        self, ctx: Context, account_id: ConnectedAccountId, text: str
    ) -> tuple[SubjectPolicy, ...]:
        """The declared subjects *text* touches: folded words first, then the classification route."""
        not_wired("governor.subjects.classify")

    async def decide(
        self, ctx: Context, account_id: ConnectedAccountId, text: str, outgoing: bool
    ) -> SubjectLevel:
        """Allowed, careful or forbidden. The only function that decides it."""
        not_wired("governor.subjects")

    async def save_policy(
        self, ctx: Context, policy: SubjectPolicy, version: datetime | None = None,
    ) -> SubjectPolicyId:
        """Add a subject policy to the bound workspace, or change one by naming its version.

        One that should stop counting is saved ``archived``; the record stays.
        """
        ctx.require("moderation.manage")
        if ctx.workspace_id is None:
            raise RefusedBeforeEffect("Choose a workspace first. اختر مساحة عمل أولًا.",
                                      reason="no_workspace")
        if not fold(policy.subject):
            raise RefusedBeforeEffect("Name the subject. سمِّ الموضوع.", reason="subject")
        return await self._store.save_subject_policy(ctx, policy, version)

    async def policy_versions(self, ctx: Context) -> Mapping[SubjectPolicyId, datetime]:
        """``id -> updated_at`` of every subject policy."""
        ctx.require("moderation.view")
        return await self._store.subject_policy_versions(ctx)
