"""Knowledge collections and who may see them."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.knowledge.ports import Collection, CollectionId, KnowledgeAudience, KnowledgeStorePort


class CollectionService:
    """Creates, changes and archives collections."""

    def __init__(self, store: KnowledgeStorePort) -> None:
        self._store = store

    async def save(self, ctx: Context, collection: Collection) -> CollectionId:
        """Add or change a collection."""
        not_wired("knowledge.collections")

    async def set_audience(
        self, ctx: Context, collection_id: CollectionId, audience: KnowledgeAudience
    ) -> None:
        """Say who may see what the collection holds; the index follows at once."""
        not_wired("knowledge.collections.audience")

    async def archive(self, ctx: Context, collection_id: CollectionId) -> None:
        """Archive a collection: its documents leave search."""
        not_wired("knowledge.collections.archive")
