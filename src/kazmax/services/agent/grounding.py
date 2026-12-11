"""Grounding: every factual claim in a draft is checked against knowledge, and cited."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.ports.agent import DraftOutput, GroundingReport
from kazmax.ports.knowledge import KnowledgeHit
from kazmax.modules.models.ports import ChatModelPort
from kazmax.services.knowledge.search import KnowledgeSearch


class GroundingChecker:
    """Finds a draft's claims, checks each against knowledge, and attaches internal citations."""

    def __init__(self, models: ChatModelPort, knowledge: KnowledgeSearch) -> None:
        self._models = models
        self._knowledge = knowledge

    async def claims(self, ctx: Context, text: str) -> tuple[str, ...]:
        """The factual claims in *text* (prices, dates, rules, names), in its own language."""
        not_wired("agent.grounding.claims")

    async def check(self, ctx: Context, draft: DraftOutput) -> GroundingReport:
        """Whether each claim is backed by public or internal knowledge; unbacked claims are findings."""
        not_wired("agent.grounding")

    async def cite(self, ctx: Context, draft: DraftOutput, hits: tuple[KnowledgeHit, ...]) -> DraftOutput:
        """*draft* with its internal citations: shown to reviewers, never posted."""
        not_wired("agent.citations")
