"""What staff do with documents: remove, refresh, and ask what an answer would be drawn from."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.knowledge.ports import (
    CollectionId,
    DocumentId,
    KnowledgeAudience,
    KnowledgeHit,
    KnowledgeStorePort,
    SearchMode,
    SourceKind,
)


def _may(ctx: Context, permission: str) -> None:
    if ctx.actor.kind is not ActorKind.SYSTEM:
        ctx.require(permission)


class KnowledgeAdminService:
    """``ingest`` is the :class:`IngestService`, ``search`` the :class:`KnowledgeSearch`."""

    def __init__(self, store: KnowledgeStorePort, ingest, search) -> None:
        self._store = store
        self._ingest = ingest
        self._search = search

    async def version(self, ctx: Context, document_id: DocumentId) -> datetime:
        """The version a change of this document names."""
        _may(ctx, "knowledge.view")
        return await self._store.document_stamp(ctx, document_id)

    async def _current(self, ctx: Context, document_id: DocumentId, version: datetime) -> None:
        if version != await self._store.document_stamp(ctx, document_id):
            raise RefusedBeforeEffect(
                "It changed since you read it. Read it again. تغيّر بعد أن قرأته. أعد قراءته.",
                reason="version")

    async def remove_document(self, ctx: Context, document_id: DocumentId, version: datetime) -> None:
        """A document or imported page goes, with its versions, pieces, vectors and files."""
        _may(ctx, "knowledge.manage")
        await self._current(ctx, document_id, version)
        await self._store.delete_document(ctx, document_id, version)

    async def refresh(self, ctx: Context, document_id: DocumentId, version: datetime) -> DocumentId:
        """A web page is read again from its address; anything else is indexed again."""
        _may(ctx, "knowledge.manage")
        await self._current(ctx, document_id, version)
        document = await self._store.document(ctx, document_id)
        if document.source_kind is SourceKind.WEB_PAGE and document.source_uri:
            return await self._ingest.import_page(ctx, document.collection_id, document.source_uri)
        await self._ingest.reindex(ctx, document_id)
        return document_id

    async def ask(
        self, ctx: Context, question: str, collection_ids: tuple[CollectionId, ...] = (),
        limit: int = 5,
    ) -> tuple[KnowledgeHit, ...]:
        """The pieces a draft's answer would be drawn from. Restricted ones never are."""
        _may(ctx, "knowledge.view")
        hits = await self._search.search(
            ctx, question, collection_ids, SearchMode.HYBRID, None, max(1, min(limit, 20)))
        return tuple(h for h in hits if h.audience is not KnowledgeAudience.RESTRICTED)
