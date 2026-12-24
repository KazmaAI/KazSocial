"""Qdrant."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import CollectionSpec, Filters, VectorHit, VectorItem, VectorPort


class QdrantStore(Adapter, VectorPort):
    """Qdrant. Stub: every method raises NotWired.

    Qdrant REST or gRPC API through qdrant-client; the tenant is a payload field with an is_tenant index,
    and every call filters on it.
    """

    option_id = "vector.qdrant"

    async def ensure_collection(self, ctx: Context, spec: CollectionSpec) -> None:
        self._not_wired()

    async def list_collections(self, ctx: Context) -> list[CollectionSpec]:
        self._not_wired()

    async def drop_collection(self, ctx: Context, collection: str) -> None:
        self._not_wired()

    async def upsert(self, ctx: Context, collection: str, items: Sequence[VectorItem]) -> int:
        self._not_wired()

    async def get(self, ctx: Context, collection: str, ids: Sequence[str]) -> list[VectorItem]:
        self._not_wired()

    async def query(
        self,
        ctx: Context,
        collection: str,
        vector: Sequence[float],
        *,
        k: int = 10,
        filters: Filters | None = None,
    ) -> list[VectorHit]:
        self._not_wired()

    async def hybrid_query(
        self,
        ctx: Context,
        collection: str,
        vector: Sequence[float],
        text: str,
        *,
        k: int = 10,
        filters: Filters | None = None,
        text_weight: float = 0.3,
    ) -> list[VectorHit]:
        self._not_wired()

    async def delete(self, ctx: Context, collection: str, ids: Sequence[str]) -> int:
        self._not_wired()

    async def delete_where(self, ctx: Context, collection: str, filters: Filters) -> int:
        self._not_wired()

    async def count(self, ctx: Context, collection: str, filters: Filters | None = None) -> int:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
