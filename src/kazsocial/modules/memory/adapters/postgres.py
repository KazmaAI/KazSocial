"""Audience memory in Postgres: one store, one place to forget.

The rules hold here, in the transaction that writes: consent, the forget
ledger, sensitive traits and who said what. ``config`` holds ``database``
(a DatabasePort), ``cipher`` (a CipherPort, for forgetting by words) and
``people`` (the conversations store, for exports).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.memory.adapters import store_forget, store_search, store_write
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.ports import (
    StaffNoteStorePort,
    Entity,
    EntityGraph,
    EntityGraphPort,
    EntityId,
    EntityKind,
    EntityLink,
    Episode,
    EpisodeId,
    EpisodeStorePort,
    ErasureCounts,
    Fact,
    FactChange,
    FactId,
    FactStorePort,
    ForgetEntry,
    ForgetKey,
    ForgetLedgerPort,
    FormMatch,
    HitKind,
    IndexItem,
    MAX_LIMIT,
    MAX_TEXT,
    MemoryDataClass,
    MemoryIndexPort,
    MemoryLifecyclePort,
    MemorySearch,
    MergeProposal,
    MergeProposalId,
    NoteId,
    PersonExport,
    PersonSummary,
    QualityCheck,
    QualityFinding,
    RecallHit,
    StaffNote,
    SummaryId,
    SummaryStorePort,
    TimeWindow,
)
from kazsocial.modules.privacy.ports import DataClass, DataSubject, ErasurePort, ErasureReport


class PostgresMemoryStore(
    Adapter,
    StaffNoteStorePort,
    EpisodeStorePort,
    FactStorePort,
    SummaryStorePort,
    EntityGraphPort,
    MemoryIndexPort,
    ForgetLedgerPort,
    MemoryLifecyclePort,
    ErasurePort,
):
    """Audience memory in Postgres.

    audience_notes, memory_episodes, memory_facts,
    memory_fact_history, memory_entities, memory_entity_links, memory_vectors (pgvector),
    memory_summaries and forget_ledger, through the platform's DatabasePort; full-text on folded
    text. Also the memory area's ErasurePort (kazsocial.modules.privacy.ports).
    """

    option_id = "memory.store.postgres"

    async def add_note(self, ctx: Context, note: StaffNote) -> NoteId:
        return await store_write.add_note(self, ctx, note)

    async def notes(self, ctx: Context, person_id: NetworkPersonId) -> tuple[StaffNote, ...]:
        return await store_write.notes(self, ctx, person_id)

    async def add_episode(self, ctx: Context, episode: Episode) -> EpisodeId:
        return await store_write.add_episode(self, ctx, episode)

    async def get_episode(self, ctx: Context, episode_id: EpisodeId) -> Episode:
        return await store_write.get_episode(self, ctx, episode_id)

    async def episodes(
        self, ctx: Context, person_id: NetworkPersonId, window: TimeWindow | None, limit: int
    ) -> tuple[Episode, ...]:
        return await store_write.episodes(self, ctx, person_id, window, limit)

    async def add_fact(self, ctx: Context, fact: Fact) -> FactId:
        return await store_write.add_fact(self, ctx, fact)

    async def replace_fact(self, ctx: Context, old_id: FactId, new: Fact, change: FactChange) -> FactId:
        return await store_write.replace_fact(self, ctx, old_id, new, change)

    async def end_fact(self, ctx: Context, fact_id: FactId, change: FactChange) -> None:
        await store_write.end_fact(self, ctx, fact_id, change)

    async def get_fact(self, ctx: Context, fact_id: FactId) -> Fact:
        return await store_write.get_fact(self, ctx, fact_id)

    async def facts(
        self, ctx: Context, person_id: NetworkPersonId, as_of: datetime | None, include_ended: bool
    ) -> tuple[Fact, ...]:
        return await store_write.facts(self, ctx, person_id, as_of, include_ended)

    async def fact_history(self, ctx: Context, fact_id: FactId) -> tuple[FactChange, ...]:
        return await store_write.fact_history(self, ctx, fact_id)

    async def save_summary(self, ctx: Context, summary: PersonSummary) -> SummaryId:
        return await store_write.save_summary(self, ctx, summary)

    async def get_summary(self, ctx: Context, person_id: NetworkPersonId) -> PersonSummary | None:
        return await store_write.get_summary(self, ctx, person_id)

    async def stale_summaries(self, ctx: Context, limit: int) -> tuple[NetworkPersonId, ...]:
        return await store_write.stale_summaries(self, ctx, limit)

    async def upsert_entity(self, ctx: Context, entity: Entity) -> EntityId:
        return await store_search.upsert_entity(self, ctx, entity)

    async def find_entities(
        self, ctx: Context, folded_name: str, kind: EntityKind | None
    ) -> tuple[Entity, ...]:
        return await store_search.find_entities(self, ctx, folded_name, kind)

    async def link_entities(self, ctx: Context, link: EntityLink) -> None:
        await store_search.link_entities(self, ctx, link)

    async def neighbours(self, ctx: Context, entity_id: EntityId, depth: int) -> EntityGraph:
        return await store_search.neighbours(self, ctx, entity_id, depth)

    async def propose_merge(self, ctx: Context, proposal: MergeProposal) -> MergeProposalId:
        return await store_search.propose_merge(self, ctx, proposal)

    async def pending_merges(self, ctx: Context) -> tuple[MergeProposal, ...]:
        return await store_search.pending_merges(self, ctx)

    async def decide_merge(self, ctx: Context, proposal_id: MergeProposalId, approve: bool) -> None:
        await store_search.decide_merge(self, ctx, proposal_id, approve)

    async def index_items(self, ctx: Context, items: tuple[IndexItem, ...]) -> None:
        await store_search.index_items(self, ctx, items)

    async def search_words(self, ctx: Context, query: MemorySearch) -> tuple[RecallHit, ...]:
        return await store_search.search_words(self, ctx, query)

    async def search_meaning(self, ctx: Context, query: MemorySearch) -> tuple[RecallHit, ...]:
        return await store_search.search_meaning(self, ctx, query)

    async def drop_from_index(self, ctx: Context, kind: HitKind, ids: tuple[UUID, ...]) -> int:
        return await store_search.drop_from_index(self, ctx, kind, ids)

    async def refuses(self, ctx: Context, keys: tuple[ForgetKey, ...]) -> bool:
        return await store_forget.refuses(self, ctx, keys)

    async def append_forget(self, ctx: Context, entry: ForgetEntry) -> int:
        return await store_forget.append_forget(self, ctx, entry)

    async def pending_forgets(self, ctx: Context) -> tuple[ForgetEntry, ...]:
        return await store_forget.pending_forgets(self, ctx)

    async def mark_applied(self, ctx: Context, seq: int, counts: ErasureCounts) -> None:
        await store_forget.mark_applied(self, ctx, seq, counts)

    async def forget_entries(
        self, ctx: Context, person_id: NetworkPersonId | None, since: datetime | None
    ) -> tuple[ForgetEntry, ...]:
        return await store_forget.forget_entries(self, ctx, person_id, since)

    async def apply_forget(self, ctx: Context, entry: ForgetEntry) -> ErasureCounts:
        return await store_forget.apply_forget(self, ctx, entry)

    async def preview_text_forget(
        self, ctx: Context, text: str, account_id: ConnectedAccountId | None
    ) -> tuple[FormMatch, ...]:
        return await store_forget.preview_text_forget(self, ctx, text, account_id)

    async def export_person(self, ctx: Context, person_id: NetworkPersonId) -> PersonExport:
        return await store_forget.export_person(self, ctx, person_id)

    async def expire_memory(self, ctx: Context, data_class: MemoryDataClass, before: datetime) -> int:
        return await store_forget.expire_memory(self, ctx, data_class, before)

    async def quality_findings(self, ctx: Context, check: QualityCheck, limit: int) -> QualityFinding:
        return await store_forget.quality_findings(self, ctx, check, limit)

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        return await store_forget.count(self, ctx, subject)

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        return await store_forget.export(self, ctx, subject)

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        return await store_forget.erase(self, ctx, subject, held)

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        return await store_forget.rectify(self, ctx, subject, changes)

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        return await store_forget.restrict(self, ctx, subject, restricted)

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        return await store_forget.expire(self, ctx, data_class, before)

    async def covered_tables(self, ctx: Context) -> list[str]:
        return list(store_forget.COVERED_TABLES)
