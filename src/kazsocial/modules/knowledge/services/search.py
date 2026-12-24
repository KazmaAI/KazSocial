"""Knowledge search: words and meaning, reranked, with a citation for every hit.

Restricted collections are never searched for the agent. Hits reach a model
inside the data fence.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.fence import FencedText
from kazsocial.modules.knowledge.ports import (
    Citation,
    CollectionId,
    KnowledgeHit,
    KnowledgeIndexPort,
    SearchMode,
)
from kazsocial.modules.models.ports import EmbeddingPort, RerankPort


class KnowledgeSearch:
    """Finds the passages and approved answers that answer a question."""

    def __init__(self, index: KnowledgeIndexPort, embeddings: EmbeddingPort, reranker: RerankPort) -> None:
        self._index = index
        self._embeddings = embeddings
        self._reranker = reranker

    async def search(
        self,
        ctx: Context,
        question: str,
        collection_ids: tuple[CollectionId, ...],
        mode: SearchMode,
        language: str | None,
        limit: int,
    ) -> tuple[KnowledgeHit, ...]:
        """The best hits for *question*, expired documents left out."""
        not_wired("knowledge.search")

    async def rerank(
        self, ctx: Context, question: str, hits: tuple[KnowledgeHit, ...]
    ) -> tuple[KnowledgeHit, ...]:
        """*hits* in the reranker's order."""
        not_wired("knowledge.search.rerank")

    async def cite(self, ctx: Context, hit: KnowledgeHit) -> Citation:
        """The citation of a hit: document, version, page and the words quoted."""
        not_wired("knowledge.citations")

    async def as_fenced(self, ctx: Context, hits: tuple[KnowledgeHit, ...]) -> tuple[FencedText, ...]:
        """Hits for a model, each fenced and labelled public or internal."""
        not_wired("knowledge.search.fenced_context")
