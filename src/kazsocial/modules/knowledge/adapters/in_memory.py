"""Knowledge in the process, for tests and evaluations.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.knowledge.ports import (
    AnswerState,
    ApprovedAnswer,
    ApprovedAnswerId,
    Chunk,
    Collection,
    CollectionId,
    DocumentId,
    DocumentRef,
    DocumentState,
    DocumentVersion,
    DocumentVersionId,
    IndexedItem,
    IndexQuery,
    KnowledgeHit,
    KnowledgeIndexPort,
    KnowledgeSource,
    KnowledgeSourceId,
    KnowledgeStorePort,
    SyncReport,
)
from kazsocial.modules.tenancy.ports import PageOf, PageRequest


class InMemoryKnowledgeStore(Adapter, KnowledgeStorePort, KnowledgeIndexPort):
    """Knowledge in the process. Stub: every method raises NotWired.

    Plain Python structures; never for production.
    """

    option_id = "knowledge.store.in_memory"

    async def collections(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[Collection, ...]:
        self._not_wired()

    async def save_collection(self, ctx: Context, collection: Collection) -> CollectionId:
        self._not_wired()

    async def archive_collection(self, ctx: Context, collection_id: CollectionId) -> None:
        self._not_wired()

    async def documents(
        self, ctx: Context, collection_id: CollectionId, state: DocumentState | None, page: PageRequest
    ) -> PageOf[DocumentRef]:
        self._not_wired()

    async def document(self, ctx: Context, document_id: DocumentId) -> DocumentRef:
        self._not_wired()

    async def save_document(self, ctx: Context, document: DocumentRef) -> DocumentId:
        self._not_wired()

    async def add_version(self, ctx: Context, version: DocumentVersion) -> DocumentVersionId:
        self._not_wired()

    async def versions(self, ctx: Context, document_id: DocumentId) -> tuple[DocumentVersion, ...]:
        self._not_wired()

    async def set_state(
        self, ctx: Context, document_id: DocumentId, state: DocumentState, detail: str
    ) -> None:
        self._not_wired()

    async def save_chunks(self, ctx: Context, chunks: tuple[Chunk, ...]) -> None:
        self._not_wired()

    async def chunks(self, ctx: Context, version_id: DocumentVersionId) -> tuple[Chunk, ...]:
        self._not_wired()

    async def document_stamp(self, ctx: Context, document_id: DocumentId) -> datetime:
        self._not_wired()

    async def delete_document(
        self, ctx: Context, document_id: DocumentId, version: datetime | None = None,
    ) -> None:
        self._not_wired()

    async def files_to_remove(self, ctx: Context, limit: int) -> tuple[str, ...]:
        self._not_wired()

    async def file_gone(self, ctx: Context, media_key: str) -> None:
        self._not_wired()

    async def expiring(self, ctx: Context, before: datetime) -> tuple[DocumentRef, ...]:
        self._not_wired()

    async def approved_answers(
        self, ctx: Context, state: AnswerState | None, page: PageRequest
    ) -> PageOf[ApprovedAnswer]:
        self._not_wired()

    async def save_approved_answer(self, ctx: Context, answer: ApprovedAnswer) -> ApprovedAnswerId:
        self._not_wired()

    async def sources(self, ctx: Context, collection_id: CollectionId | None) -> tuple[KnowledgeSource, ...]:
        self._not_wired()

    async def save_source(self, ctx: Context, source: KnowledgeSource) -> KnowledgeSourceId:
        self._not_wired()

    async def record_sync(self, ctx: Context, report: SyncReport) -> None:
        self._not_wired()

    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        self._not_wired()

    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        self._not_wired()

    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        self._not_wired()
