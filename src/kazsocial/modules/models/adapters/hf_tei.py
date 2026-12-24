"""Hugging Face Text Embeddings Inference.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
    EmbeddingPort,
    EmbeddingRequest,
    EmbeddingResult,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
    RerankPort,
    RerankRequest,
    RerankScore,
)


class HuggingFaceTEIProvider(Adapter, ModelProviderPort, EmbeddingPort, RerankPort):
    """Hugging Face TEI. Stub: every method raises NotWired.

    Text Embeddings Inference (/embed, /rerank), self-hosted.
    """

    option_id = "model.provider.hf_tei"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        self._not_wired()

    async def rerank(self, ctx: Context, request: RerankRequest) -> tuple[RerankScore, ...]:
        self._not_wired()
