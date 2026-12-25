"""Knowledge collections and who may see them."""

from __future__ import annotations

from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.knowledge.ports import Collection, CollectionId, KnowledgeAudience, KnowledgeStorePort


class CollectionService:
    """Creates, changes and archives collections."""

    def __init__(self, store: KnowledgeStorePort) -> None:
        self._store = store

    async def save(self, ctx: Context, collection: Collection) -> CollectionId:
        """Add or change a collection."""
        if not collection.name.strip():
            raise RefusedBeforeEffect("Name the collection. اكتب اسمًا للمجموعة.", reason="no_name")
        return await self._store.save_collection(ctx, collection)

    async def set_audience(
        self, ctx: Context, collection_id: CollectionId, audience: KnowledgeAudience
    ) -> None:
        """Say who may see what the collection holds; the index follows at once."""
        for found in await self._store.collections(ctx, None):
            if found.id == collection_id:
                # Search reads the audience from the collection itself.
                await self._store.save_collection(ctx, replace(found, audience=KnowledgeAudience(audience)))
                return
        raise RefusedBeforeEffect("The collection is not there. المجموعة غير موجودة.", reason="not_found")

    async def archive(self, ctx: Context, collection_id: CollectionId) -> None:
        """Archive a collection: its documents leave search."""
        await self._store.archive_collection(ctx, collection_id)
