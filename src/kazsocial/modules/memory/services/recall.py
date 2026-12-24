"""Recall: words, meaning, links and recency, ranked on evidence, read through the data fence.

The question's content words are folded (both languages, stop words out,
the Arabic article and possessives handled), its time words set a window
("last week", "الأسبوع الماضي", "in March", "قبل أسبوعين"), and full-text,
vector and graph hits are fused, reranked and cut to what is evidence. A
recall that could not reach a channel says so.

Designs from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/memory/recall.py``, ``query_terms.py``, ``time_words.py``.
"""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.fence import FencedText
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.ports import (
    EntityGraphPort,
    Fact,
    FactStorePort,
    MemoryIndexPort,
    MemorySearch,
    RecallHit,
    RecallResult,
    TimeWindow,
)
from kazsocial.modules.models.ports import EmbeddingPort, RerankPort


class RecallService:
    """Finds what memory holds that answers a question."""

    def __init__(
        self,
        index: MemoryIndexPort,
        facts: FactStorePort,
        graph: EntityGraphPort,
        embeddings: EmbeddingPort,
        reranker: RerankPort,
    ) -> None:
        self._index = index
        self._facts = facts
        self._graph = graph
        self._embeddings = embeddings
        self._reranker = reranker

    async def recall(
        self,
        ctx: Context,
        account_id: ConnectedAccountId,
        person_id: NetworkPersonId | None,
        question: str,
        now: datetime,
        time_zone: str,
    ) -> RecallResult:
        """The memories that answer *question*, best first, within a deadline."""
        not_wired("memory.recall")

    async def content_terms(self, ctx: Context, question: str) -> tuple[str, ...]:
        """The folded words that carry the question."""
        not_wired("memory.recall.query_terms")

    async def read_time(
        self, ctx: Context, question: str, now: datetime, time_zone: str
    ) -> TimeWindow | None:
        """The time a question asks about, in English and Arabic, with no model."""
        not_wired("memory.recall.time_words")

    async def word_hits(self, ctx: Context, search: MemorySearch) -> tuple[RecallHit, ...]:
        """Full-text hits on folded content words."""
        not_wired("memory.recall.full_text")

    async def meaning_hits(self, ctx: Context, search: MemorySearch) -> tuple[RecallHit, ...]:
        """Nearest memories by meaning."""
        not_wired("memory.recall.vector")

    async def graph_hits(self, ctx: Context, search: MemorySearch) -> tuple[RecallHit, ...]:
        """Memories linked to the entities the question names."""
        not_wired("memory.recall.graph")

    async def rerank(self, ctx: Context, question: str, hits: tuple[RecallHit, ...]) -> tuple[RecallHit, ...]:
        """*hits* in the reranker's order, with those below the evidence bar dropped."""
        not_wired("memory.recall.rerank")

    async def facts_as_of(self, ctx: Context, person_id: NetworkPersonId, at: datetime) -> tuple[Fact, ...]:
        """A person's facts as they stood at *at*."""
        not_wired("memory.recall.as_of")

    async def as_fenced(self, ctx: Context, result: RecallResult, locale: Locale) -> FencedText:
        """The recall block for a model: memory read back is outside text, each line tagged by source."""
        not_wired("memory.recall.fenced_block")
