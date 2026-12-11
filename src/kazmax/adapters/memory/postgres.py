"""Audience memory in Postgres: one store, one place to forget.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import datetime
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.ports.memory import (
    AudiencePerson,
    AudiencePersonId,
    AudienceStorePort,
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
    HandleRecord,
    HitKind,
    IndexItem,
    MemoryDataClass,
    MemoryIndexPort,
    MemoryLifecyclePort,
    MemorySearch,
    MergeProposal,
    MergeProposalId,
    NoteId,
    PeopleQuery,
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
from kazmax.modules.privacy.ports import DataClass, DataSubject, ErasurePort, ErasureReport
from kazmax.modules.tenancy.ports import PageOf, PageRequest
from kazmax.ports.x import XAccountId


class PostgresMemoryStore(
    Adapter,
    AudienceStorePort,
    EpisodeStorePort,
    FactStorePort,
    SummaryStorePort,
    EntityGraphPort,
    MemoryIndexPort,
    ForgetLedgerPort,
    MemoryLifecyclePort,
    ErasurePort,
):
    """Audience memory in Postgres. Stub: every method raises NotWired.

    audience_people, audience_handles, audience_notes, memory_episodes, memory_facts,
    memory_fact_history, memory_entities, memory_entity_links, memory_vectors (pgvector),
    memory_summaries and forget_ledger, through the platform's DatabasePort; full-text on folded
    text. Also the memory area's ErasurePort (kazmax.modules.privacy.ports).
    """

    option_id = "memory.store.postgres"

    async def find_person(
        self, ctx: Context, x_account_id: XAccountId, x_user_id: str
    ) -> AudiencePerson | None:
        self._not_wired()

    async def get_person(self, ctx: Context, person_id: AudiencePersonId) -> AudiencePerson:
        self._not_wired()

    async def upsert_person(self, ctx: Context, person: AudiencePerson) -> AudiencePersonId:
        self._not_wired()

    async def find_people(
        self, ctx: Context, x_account_id: XAccountId, query: PeopleQuery, page: PageRequest
    ) -> PageOf[AudiencePerson]:
        self._not_wired()

    async def record_handle(
        self, ctx: Context, person_id: AudiencePersonId, handle: str, seen_at: datetime
    ) -> None:
        self._not_wired()

    async def handle_history(self, ctx: Context, person_id: AudiencePersonId) -> tuple[HandleRecord, ...]:
        self._not_wired()

    async def add_note(self, ctx: Context, note: StaffNote) -> NoteId:
        self._not_wired()

    async def notes(self, ctx: Context, person_id: AudiencePersonId) -> tuple[StaffNote, ...]:
        self._not_wired()

    async def add_episode(self, ctx: Context, episode: Episode) -> EpisodeId:
        self._not_wired()

    async def get_episode(self, ctx: Context, episode_id: EpisodeId) -> Episode:
        self._not_wired()

    async def episodes(
        self, ctx: Context, person_id: AudiencePersonId, window: TimeWindow | None, limit: int
    ) -> tuple[Episode, ...]:
        self._not_wired()

    async def add_fact(self, ctx: Context, fact: Fact) -> FactId:
        self._not_wired()

    async def replace_fact(self, ctx: Context, old_id: FactId, new: Fact, change: FactChange) -> FactId:
        self._not_wired()

    async def end_fact(self, ctx: Context, fact_id: FactId, change: FactChange) -> None:
        self._not_wired()

    async def get_fact(self, ctx: Context, fact_id: FactId) -> Fact:
        self._not_wired()

    async def facts(
        self, ctx: Context, person_id: AudiencePersonId, as_of: datetime | None, include_ended: bool
    ) -> tuple[Fact, ...]:
        self._not_wired()

    async def fact_history(self, ctx: Context, fact_id: FactId) -> tuple[FactChange, ...]:
        self._not_wired()

    async def save_summary(self, ctx: Context, summary: PersonSummary) -> SummaryId:
        self._not_wired()

    async def get_summary(self, ctx: Context, person_id: AudiencePersonId) -> PersonSummary | None:
        self._not_wired()

    async def stale_summaries(self, ctx: Context, limit: int) -> tuple[AudiencePersonId, ...]:
        self._not_wired()

    async def upsert_entity(self, ctx: Context, entity: Entity) -> EntityId:
        self._not_wired()

    async def find_entities(
        self, ctx: Context, folded_name: str, kind: EntityKind | None
    ) -> tuple[Entity, ...]:
        self._not_wired()

    async def link_entities(self, ctx: Context, link: EntityLink) -> None:
        self._not_wired()

    async def neighbours(self, ctx: Context, entity_id: EntityId, depth: int) -> EntityGraph:
        self._not_wired()

    async def propose_merge(self, ctx: Context, proposal: MergeProposal) -> MergeProposalId:
        self._not_wired()

    async def pending_merges(self, ctx: Context) -> tuple[MergeProposal, ...]:
        self._not_wired()

    async def decide_merge(self, ctx: Context, proposal_id: MergeProposalId, approve: bool) -> None:
        self._not_wired()

    async def index_items(self, ctx: Context, items: tuple[IndexItem, ...]) -> None:
        self._not_wired()

    async def search_words(self, ctx: Context, query: MemorySearch) -> tuple[RecallHit, ...]:
        self._not_wired()

    async def search_meaning(self, ctx: Context, query: MemorySearch) -> tuple[RecallHit, ...]:
        self._not_wired()

    async def drop_from_index(self, ctx: Context, kind: HitKind, ids: tuple[UUID, ...]) -> int:
        self._not_wired()

    async def refuses(self, ctx: Context, keys: tuple[ForgetKey, ...]) -> bool:
        self._not_wired()

    async def append_forget(self, ctx: Context, entry: ForgetEntry) -> int:
        self._not_wired()

    async def pending_forgets(self, ctx: Context) -> tuple[ForgetEntry, ...]:
        self._not_wired()

    async def mark_applied(self, ctx: Context, seq: int, counts: ErasureCounts) -> None:
        self._not_wired()

    async def forget_entries(
        self, ctx: Context, person_id: AudiencePersonId | None, since: datetime | None
    ) -> tuple[ForgetEntry, ...]:
        self._not_wired()

    async def apply_forget(self, ctx: Context, entry: ForgetEntry) -> ErasureCounts:
        self._not_wired()

    async def preview_text_forget(
        self, ctx: Context, text: str, x_account_id: XAccountId | None
    ) -> tuple[FormMatch, ...]:
        self._not_wired()

    async def export_person(self, ctx: Context, person_id: AudiencePersonId) -> PersonExport:
        self._not_wired()

    async def expire_memory(self, ctx: Context, data_class: MemoryDataClass, before: datetime) -> int:
        self._not_wired()

    async def quality_findings(self, ctx: Context, check: QualityCheck, limit: int) -> QualityFinding:
        self._not_wired()

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        self._not_wired()

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        self._not_wired()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        self._not_wired()

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        self._not_wired()

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        self._not_wired()

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        self._not_wired()

    async def covered_tables(self, ctx: Context) -> list[str]:
        self._not_wired()
