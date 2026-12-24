"""Search engines that can hold the knowledge index.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.knowledge.ports import IndexedItem, IndexQuery, KnowledgeHit, KnowledgeIndexPort


class VectorStoreIndex(Adapter, KnowledgeIndexPort):
    """Knowledge index on the vector store. Stub: every method raises NotWired.

    The platform's VectorPort (kazsocial.modules.storage.ports) for meaning, Postgres full-text for words.
    """

    option_id = "knowledge.index.vector_store"

    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        self._not_wired()

    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        self._not_wired()

    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        self._not_wired()


class OpenSearchIndex(Adapter, KnowledgeIndexPort):
    """Knowledge index on OpenSearch. Stub: every method raises NotWired.

    OpenSearch with BM25 and k-NN, the Arabic analyzer, and a hybrid search pipeline.
    """

    option_id = "knowledge.index.opensearch"

    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        self._not_wired()

    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        self._not_wired()

    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        self._not_wired()


class ElasticsearchIndex(Adapter, KnowledgeIndexPort):
    """Knowledge index on Elasticsearch. Stub: every method raises NotWired.

    Elasticsearch with BM25, dense vectors and reciprocal rank fusion; the Arabic analyzer.
    """

    option_id = "knowledge.index.elasticsearch"

    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        self._not_wired()

    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        self._not_wired()

    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        self._not_wired()


class AzureAISearchIndex(Adapter, KnowledgeIndexPort):
    """Knowledge index on Azure AI Search. Stub: every method raises NotWired.

    Azure AI Search hybrid queries with semantic ranking and the Arabic Microsoft analyzer.
    """

    option_id = "knowledge.index.azure_ai_search"

    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        self._not_wired()

    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        self._not_wired()

    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        self._not_wired()
