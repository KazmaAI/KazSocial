"""The reviewer agent: a second model that critiques every draft before a person sees it."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.agent.ports import AgentRequest, DraftOutput, DraftReview
from kazsocial.modules.behaviour.ports import BehaviourProfile
from kazsocial.modules.models.ports import ChatModelPort


class ReviewerAgent:
    """Critiques drafts against the brand voice, the stances, the policies and the sources."""

    def __init__(self, models: ChatModelPort) -> None:
        self._models = models

    async def review(
        self, ctx: Context, draft: DraftOutput, request: AgentRequest, profile: BehaviourProfile
    ) -> DraftReview:
        """Approve, ask for changes, reject, or hand to a person; an invented opinion is always a finding."""
        not_wired("agent.reviewer")

    async def revise(self, ctx: Context, draft: DraftOutput, review: DraftReview) -> DraftOutput:
        """Apply the reviewer's own changes, once; a second failure goes to a person."""
        not_wired("agent.reviewer.revise")
