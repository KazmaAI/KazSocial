"""Per-person summaries, kept current as new memories arrive."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import NetworkPersonId
from kazsocial.modules.memory.ports import (
    EpisodeStorePort,
    FactStorePort,
    PersonSummary,
    SummaryStorePort,
)
from kazsocial.modules.models.ports import ChatModelPort


class SummaryService:
    """Writes and refreshes the short account of each person."""

    def __init__(
        self,
        summaries: SummaryStorePort,
        facts: FactStorePort,
        episodes: EpisodeStorePort,
        models: ChatModelPort,
    ) -> None:
        self._summaries = summaries
        self._facts = facts
        self._episodes = episodes
        self._models = models

    async def summarise(self, ctx: Context, person_id: NetworkPersonId) -> PersonSummary:
        """A new summary from the person's current facts and recent interactions; nothing forgotten."""
        not_wired("memory.summaries")

    async def refresh_stale(self, ctx: Context, limit: int) -> int:
        """Rewrite the summaries older than their newest memory; the count rewritten."""
        not_wired("memory.summaries.refresh")
