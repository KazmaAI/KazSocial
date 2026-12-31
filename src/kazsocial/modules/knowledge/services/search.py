"""Knowledge search: words and meaning, reranked, with a citation for every hit.

Restricted collections are never searched for the agent. Hits reach a model
inside the data fence. Without an embedding model the search is by words.
"""

from __future__ import annotations

import re
from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import KazSocialError
from kazsocial.kernel.fence import FencedText, FenceSource
from kazsocial.kernel.text import fold
from kazsocial.modules.knowledge.ports import (
    Citation,
    CollectionId,
    IndexQuery,
    KnowledgeAudience,
    KnowledgeHit,
    KnowledgeIndexPort,
    SearchMode,
)
from kazsocial.modules.models.ports import (
    EmbeddingPort,
    EmbeddingPurpose,
    EmbeddingRequest,
    RerankPort,
    RerankRequest,
)
from kazsocial.modules.storage.ports import could_not_tell

_MOST_HITS = 50
_MOST_CHARS = 2000
_MOST_TERMS = 32
_QUOTE = 300
#: Words that say nothing about the subject, in both languages, already folded.
_STOP = frozenset(fold(
    "a an and are at can do does for how i in is it of on or our the to we what when where you your "
    "من في على إلى عن ما متى أين كيف هل هو هي أو و أن مع هذا هذه"
).split())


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
        asked = question.strip()[:_MOST_CHARS]
        if not asked:
            return ()
        words = list(dict.fromkeys(re.findall(r"\w+", fold(asked))))
        terms = tuple([w for w in words if w not in _STOP] or words)[:_MOST_TERMS]
        vector = None
        if mode is not SearchMode.FULL_TEXT:
            try:
                result = await self._embeddings.embed(
                    ctx, EmbeddingRequest((asked,), purpose=EmbeddingPurpose.QUERY))
                vector = result.vectors[0] if result.vectors else None
            except KazSocialError as exc:
                # No model, or a model that cannot be reached: the words answer.
                # A read that did not happen (the route or secret in the database
                # did not answer) is not "no model": surface it, so the draft is
                # held and retried instead of being grounded on a silent
                # words-only search. A connection failure still falls back.
                if could_not_tell(exc) and not isinstance(exc, ConnectionError):
                    raise
                vector = None
        if mode is SearchMode.VECTOR and vector is not None:
            terms = ()
        return await self._index.search_index(ctx, IndexQuery(
            text=asked, folded_terms=terms, vector=vector, mode=mode, collection_ids=collection_ids,
            # No language filter: an Arabic question finds English knowledge, and the reverse.
            language=None, limit=max(1, min(limit, _MOST_HITS))))

    async def rerank(
        self, ctx: Context, question: str, hits: tuple[KnowledgeHit, ...]
    ) -> tuple[KnowledgeHit, ...]:
        """*hits* in the reranker's order."""
        if not hits:
            return ()
        scores = await self._reranker.rerank(
            ctx, RerankRequest(question, tuple(hit.text for hit in hits)))
        ranked = {s.index: s.score for s in scores if 0 <= s.index < len(hits)}
        first = tuple(replace(hits[at], score=score) for at, score in ranked.items())
        return first + tuple(hit for at, hit in enumerate(hits) if at not in ranked)

    async def cite(self, ctx: Context, hit: KnowledgeHit) -> Citation:
        """The citation of a hit: document, version, page and, for public knowledge, the words."""
        if hit.audience is not KnowledgeAudience.PUBLIC:
            return replace(hit.citation, quote="")
        return replace(hit.citation, quote=(hit.citation.quote or hit.text)[:_QUOTE])

    async def as_fenced(self, ctx: Context, hits: tuple[KnowledgeHit, ...]) -> tuple[FencedText, ...]:
        """Hits for a model, each fenced and labelled public or internal."""
        return tuple(
            FencedText(
                FenceSource.KNOWLEDGE, hit.text,
                origin=f"{hit.citation.kind.value}:{hit.citation.ref_id}:v{hit.citation.version}:"
                       f"{hit.audience.value}"
                       + ("" if hit.audience is KnowledgeAudience.PUBLIC else ":do-not-quote"))
            for hit in hits if hit.audience is not KnowledgeAudience.RESTRICTED)
