"""Models served by Azure AI Foundry outside Azure OpenAI.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
    ChatChunk,
    ChatModelPort,
    ChatRequest,
    ChatResponse,
    EmbeddingPort,
    EmbeddingRequest,
    EmbeddingResult,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
)


class AzureAIFoundryProvider(Adapter, ModelProviderPort, ChatModelPort, EmbeddingPort):
    """Azure AI Foundry models. Stub: every method raises NotWired.

    The Azure AI Model Inference API: serverless and managed deployments of Jais, Llama, Mistral,
    Phi, Cohere and other catalogue models.
    """

    option_id = "model.provider.azure_ai_foundry"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        self._not_wired()

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        self._not_wired()

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        self._not_wired()

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        self._not_wired()
