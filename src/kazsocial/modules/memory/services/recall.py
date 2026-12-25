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

import asyncio
from dataclasses import replace
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.fence import FencedText, FenceSource
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.ports import (
    EntityGraphPort,
    Fact,
    FactStorePort,
    HitKind,
    MemoryIndexPort,
    MemorySearch,
    RecallChannel,
    RecallHit,
    RecallResult,
    Speaker,
    TimeWindow,
)
from kazsocial.modules.models.ports import (
    EmbeddingPort,
    EmbeddingPurpose,
    EmbeddingRequest,
    RerankPort,
    RerankRequest,
)
from kazsocial.modules.memory.services.time_words import time_window
from kazsocial.modules.memory.words import words

_LIMIT = 20
#: Seconds each channel has before the answer goes without it.
_DEADLINE = 5.0
#: A reranker score at or below this is not evidence.
_EVIDENCE = 0.0
_PARTIAL = Bilingual(
    "Part of memory could not be searched.", "تعذّر البحث في جزء من الذاكرة.")
_STOP = frozenset(words(
    "a an the is are was were be been am do does did have has had i you he she it we they them "
    "their his her its my your our me him us of to in on at for with from by about and or but not "
    "what when where who why how which that this these those there say said tell told can could "
    "would should will shall any some if as so than then too very just please last week month year "
    "today yesterday ago "
    "ما ماذا متى أين من هو هي هم أنا أنت نحن هذا هذه ذلك تلك في على إلى عن مع أن إن كان كانت قال "
    "قالت قالوا هل كم كيف لماذا أي و أو لكن لا لم لن قد كل بعض الذي التي اللي شو وش ليش وين قبل "
    "بعد الماضي الأسبوع الشهر السنة العام اليوم أمس"))


def _arabic(word: str) -> bool:
    return "\u0600" <= word[0] <= "\u06ff"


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
        terms = await self.content_terms(ctx, question)
        window = await self.read_time(ctx, question, now, time_zone)
        search = MemorySearch(account_id, person_id, terms, window=window, limit=_LIMIT)
        channels = {
            RecallChannel.FULL_TEXT: self.word_hits,
            RecallChannel.VECTOR: self.meaning_hits,
            RecallChannel.GRAPH: self.graph_hits,
        }
        found = await asyncio.gather(
            *(asyncio.wait_for(channel(ctx, search), _DEADLINE) for channel in channels.values()),
            return_exceptions=True)
        missing, scores, hits = set(), {}, {}
        for name, result in zip(channels, found):
            if isinstance(result, Exception):
                missing.add(name)  # the agent is told the answer is partial
                continue
            if isinstance(result, BaseException):
                raise result
            for rank, hit in enumerate(result):
                key = (hit.kind, hit.id)
                scores[key] = scores.get(key, 0.0) + 1.0 / (60 + rank)
                seen = hits.get(key)
                hits[key] = hit if seen is None else replace(
                    seen, channels=seen.channels | hit.channels)
        fused = tuple(
            replace(hits[key], score=scores[key])
            for key in sorted(scores, key=scores.get, reverse=True))[:_LIMIT]
        try:
            fused = await asyncio.wait_for(self.rerank(ctx, question, fused), _DEADLINE)
        except Exception:  # without a reranker, the fused order stands
            pass
        return RecallResult(fused, not missing, frozenset(missing), window)

    async def content_terms(self, ctx: Context, question: str) -> tuple[str, ...]:
        """The folded words that carry the question."""
        terms: list[str] = []
        for word in words(question):
            if word in _STOP:
                continue
            if word.startswith("ال") and len(word) > 4:
                word = word[2:]
            for ending in ("هما", "هم", "ها", "نا", "كم", "ي"):
                if word.endswith(ending) and len(word) - len(ending) >= 3 and _arabic(word):
                    word = word[: -len(ending)]
                    break
            if len(word) > 1 and word not in _STOP and word not in terms:
                terms.append(word)
        return tuple(terms)

    async def read_time(
        self, ctx: Context, question: str, now: datetime, time_zone: str
    ) -> TimeWindow | None:
        """The time a question asks about, in English and Arabic, with no model."""
        return time_window(question, now, time_zone)

    async def word_hits(self, ctx: Context, search: MemorySearch) -> tuple[RecallHit, ...]:
        """Full-text hits on folded content words."""
        return await self._index.search_words(ctx, search)

    async def meaning_hits(self, ctx: Context, search: MemorySearch) -> tuple[RecallHit, ...]:
        """Nearest memories by meaning."""
        if search.vector is None:
            if not search.terms:
                return ()
            result = await self._embeddings.embed(ctx, EmbeddingRequest(
                (" ".join(search.terms),), purpose=EmbeddingPurpose.QUERY))
            search = replace(search, vector=result.vectors[0], embedding_model=result.model)
        return await self._index.search_meaning(ctx, search)

    async def graph_hits(self, ctx: Context, search: MemorySearch) -> tuple[RecallHit, ...]:
        """Memories linked to the entities the question names."""
        hits: dict = {}
        for term in search.terms:
            for entity in await self._graph.find_entities(ctx, term, None):
                around = await self._graph.neighbours(ctx, entity.id, 1)
                # Another person's entity never answers a question about this one.
                names = {
                    item.id: item.name for item in around.entities
                    if item.person_id in (None, search.person_id)
                }
                if entity.id not in names:
                    continue
                for link in around.links:
                    if link.from_id in names and link.to_id in names:
                        hits[(link.from_id, link.to_id, link.relation)] = RecallHit(
                            HitKind.ENTITY, link.to_id if link.from_id == entity.id else link.from_id,
                            f"{names[link.from_id]} {link.relation} {names[link.to_id]}", 1.0,
                            frozenset({RecallChannel.GRAPH}), link.provenance, Speaker.THE_MODEL)
        return tuple(hits.values())[:search.limit]

    async def rerank(self, ctx: Context, question: str, hits: tuple[RecallHit, ...]) -> tuple[RecallHit, ...]:
        """*hits* in the reranker's order, with those below the evidence bar dropped."""
        if not hits:
            return hits
        scores = await self._reranker.rerank(
            ctx, RerankRequest(question, tuple(hit.text for hit in hits)))
        return tuple(
            replace(hits[item.index], score=item.score)
            for item in sorted(scores, key=lambda item: item.score, reverse=True)
            if item.score > _EVIDENCE and 0 <= item.index < len(hits)
        )

    async def facts_as_of(self, ctx: Context, person_id: NetworkPersonId, at: datetime) -> tuple[Fact, ...]:
        """A person's facts as they stood at *at*."""
        return await self._facts.facts(ctx, person_id, at, False)

    async def as_fenced(self, ctx: Context, result: RecallResult, locale: Locale) -> FencedText:
        """The recall block for a model: memory read back is outside text, each line tagged by source."""
        lines = [
            f"[{hit.provenance.value} | {hit.speaker.value}"
            f"{' | ' + hit.said_at.date().isoformat() if hit.said_at else ''}] "
            f"{' '.join(hit.text.split())}"
            for hit in result.hits
        ]
        if not result.complete:
            lines.append(_PARTIAL.text(locale))
        return FencedText(FenceSource.MEMORY, "\n".join(lines), language=locale.value)
