"""Writing memory: every writer asks the forget ledger first.

The order of every write: the forget ledger, the sensitive-trait guard, the
speaker and provenance checks, then the store and the index. Outside text
is never filed as the organisation's statement; the organisation's own
posts are. ``memory.fact_added`` and ``memory.fact_changed`` are written.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import KazSocialError, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.ports import (
    ChangeReason,
    Episode,
    EpisodeId,
    EpisodeKind,
    EpisodeStorePort,
    Fact,
    FactCandidate,
    FactChange,
    FactId,
    FactStorePort,
    ForgetLedgerPort,
    HitKind,
    IndexItem,
    MemoryIndexPort,
    Provenance,
    Speaker,
)
from kazsocial.modules.models.ports import EmbeddingPort, EmbeddingPurpose, EmbeddingRequest
from kazsocial.modules.memory.services.sensitive import SensitiveTraitGuard


def _as_fact(candidate: FactCandidate, person_id: NetworkPersonId) -> Fact:
    return Fact(
        id=FactId(new_id()), person_id=person_id, topic=candidate.topic,
        subject=candidate.subject, predicate=candidate.predicate, value=candidate.value,
        provenance=candidate.provenance, speaker=candidate.speaker,
        recorded_at=datetime.now(timezone.utc), source_ref=candidate.source_ref,
        quote=candidate.quote, confidence=candidate.confidence, polarity=candidate.polarity)


def _fact_text(fact: Fact) -> str:
    return f"{fact.subject} {fact.predicate} {fact.value}"


def _member(ctx: Context):
    return ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None


class MemoryWriter:
    """Stores interactions and facts, behind the ledger and the guards."""

    def __init__(
        self,
        episodes: EpisodeStorePort,
        facts: FactStorePort,
        index: MemoryIndexPort,
        ledger: ForgetLedgerPort,
        guard: SensitiveTraitGuard,
        embeddings: EmbeddingPort,
    ) -> None:
        self._episodes = episodes
        self._facts = facts
        self._index = index
        self._ledger = ledger
        self._guard = guard
        self._embeddings = embeddings

    async def _index_new(self, ctx, kind, item_id, person_id, text, said_at, language) -> None:
        """Index what was just stored. With no embedding model, it is found by words."""
        if self._embeddings is None or not text:
            return
        try:
            await self.index(ctx, (IndexItem(
                kind, item_id, person_id, text, fold(text), None, "", said_at, language),))
        except KazSocialError:
            pass

    async def record_episode(self, ctx: Context, episode: Episode) -> EpisodeId | None:
        """Store an interaction; None when the ledger refuses it. Sensitive spans are removed first."""
        if episode.person_id is not None:
            findings = await self._guard.screen(ctx, episode.text, episode.language)
            text = await self._guard.without_sensitive(ctx, episode.text, findings)
            episode = replace(episode, text=text)
        try:
            added = await self._episodes.add_episode(ctx, episode)
        except RefusedBeforeEffect:
            return None
        await self._index_new(ctx, HitKind.EPISODE, added, episode.person_id, episode.text,
                              episode.said_at, episode.language)
        return added

    async def record_org_post(
        self, ctx: Context, account_id: ConnectedAccountId, content_id: str, text: str, at: datetime
    ) -> EpisodeId | None:
        """Store one of the organisation's own posts: its own statement."""
        return await self.record_episode(ctx, Episode(
            id=EpisodeId(new_id()), person_id=None, kind=EpisodeKind.OUR_REPLY, text=text,
            provenance=Provenance.ORG_POST, speaker=Speaker.THE_ORGANISATION, said_at=at,
            content_id=content_id, account_id=account_id))

    async def file_fact(
        self, ctx: Context, candidate: FactCandidate, person_id: NetworkPersonId
    ) -> FactId | None:
        """File a fact with its provenance and speaker; None when refused (ledger, sensitive, speaker)."""
        if not await self._guard.allows_fact(ctx, candidate):
            return None
        fact = _as_fact(candidate, person_id)
        try:
            added = await self._facts.add_fact(ctx, fact)
        except RefusedBeforeEffect:
            return None
        await self._index_new(ctx, HitKind.FACT, added, person_id, _fact_text(fact),
                              fact.recorded_at, fact.language)
        return added

    async def apply_change(
        self, ctx: Context, old: Fact, candidate: FactCandidate, reason: ChangeReason
    ) -> FactId:
        """Replace a fact with a newer one, keeping the history (changes over time)."""
        if old.person_id is None or not await self._guard.allows_fact(ctx, candidate):
            raise RefusedBeforeEffect(
                "This change cannot be kept. لا يمكن حفظ هذا التغيير.", reason="refused_change")
        new = _as_fact(candidate, old.person_id)
        added = await self._facts.replace_fact(ctx, old.id, new, FactChange(
            old.id, reason, new.recorded_at, old.value, new.value, new.id, _member(ctx)))
        await self._index_new(ctx, HitKind.FACT, added, old.person_id, _fact_text(new),
                              new.recorded_at, new.language)
        return added

    async def end_fact(self, ctx: Context, fact_id: FactId, reason: ChangeReason) -> None:
        """Close a fact that stopped being true, keeping the history."""
        # The store reads the value it ends, so none is given here.
        await self._facts.end_fact(ctx, fact_id, FactChange(
            fact_id, reason, datetime.now(timezone.utc), None, None, by=_member(ctx)))

    async def index(self, ctx: Context, items: tuple[IndexItem, ...]) -> None:
        """Add memories to the word and meaning indexes, with folded text and vectors."""
        missing = [item for item in items if item.vector is None and item.text]
        if missing:
            result = await self._embeddings.embed(ctx, EmbeddingRequest(
                tuple(item.text for item in missing), purpose=EmbeddingPurpose.DOCUMENT))
            made = {
                item.id: replace(item, vector=vector, embedding_model=result.model)
                for item, vector in zip(missing, result.vectors)
            }
            items = tuple(made.get(item.id, item) for item in items)
        await self._index.index_items(ctx, items)
