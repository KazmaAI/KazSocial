"""Vectors: meaning search over memory and knowledge.

pgvector, inside the one Postgres database, is the default: a forget or a
retention rule then acts in one place (docs/04-decisions.md, decision 4).
Every other store is an option for organisations that already run one. An
adapter keeps each tenant apart, by a collection per tenant or a tenant
filter on every call, and never answers across tenants.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from kazmax.kernel.context import Context
from kazmax.kernel.base import Port, tenantless


class DistanceMetric(StrEnum):
    COSINE = "cosine"
    DOT = "dot"
    L2 = "l2"


@dataclass(frozen=True, slots=True)
class CollectionSpec:
    """A named set of vectors made by one embedding model."""

    name: str
    dimensions: int
    model: str
    metric: DistanceMetric = DistanceMetric.COSINE


@dataclass(frozen=True, slots=True)
class VectorItem:
    id: str
    vector: Sequence[float]
    metadata: Mapping[str, object] = field(default_factory=dict)
    #: Folded text, for stores that also rank by words (hybrid search).
    text: str | None = None


@dataclass(frozen=True, slots=True)
class VectorHit:
    id: str
    score: float
    metadata: Mapping[str, object] = field(default_factory=dict)


#: Equality filters on metadata, such as ``{"x_account_id": "...", "language": "ar"}``.
Filters = Mapping[str, object]


class VectorPort(Port):
    """One vector store."""

    @abstractmethod
    async def ensure_collection(self, ctx: Context, spec: CollectionSpec) -> None:
        """Create the tenant's collection if it does not exist; refuse a changed dimension."""

    @abstractmethod
    async def list_collections(self, ctx: Context) -> list[CollectionSpec]:
        """The tenant's collections."""

    @abstractmethod
    async def drop_collection(self, ctx: Context, collection: str) -> None:
        """Remove a collection and every vector in it."""

    @abstractmethod
    async def upsert(self, ctx: Context, collection: str, items: Sequence[VectorItem]) -> int:
        """Insert or replace *items*; return how many were written."""

    @abstractmethod
    async def get(self, ctx: Context, collection: str, ids: Sequence[str]) -> list[VectorItem]:
        """The stored items with these ids."""

    @abstractmethod
    async def query(
        self,
        ctx: Context,
        collection: str,
        vector: Sequence[float],
        *,
        k: int = 10,
        filters: Filters | None = None,
    ) -> list[VectorHit]:
        """The *k* nearest items to *vector*."""

    @abstractmethod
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
        """Rank by meaning and by words together (*text* already folded)."""

    @abstractmethod
    async def delete(self, ctx: Context, collection: str, ids: Sequence[str]) -> int:
        """Delete items by id; return how many were removed."""

    @abstractmethod
    async def delete_where(self, ctx: Context, collection: str, filters: Filters) -> int:
        """Delete every item matching *filters* (the forget and retention paths)."""

    @abstractmethod
    async def count(self, ctx: Context, collection: str, filters: Filters | None = None) -> int:
        """How many items match."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the store answers."""
