"""A vLLM server.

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
    RerankPort,
    RerankRequest,
    RerankScore,
    SpeechToTextPort,
    Transcription,
    TranscriptionRequest,
)


class VLLMProvider(Adapter, ModelProviderPort, ChatModelPort, EmbeddingPort, RerankPort, SpeechToTextPort):
    """vLLM server. Stub: every method raises NotWired.

    vLLM's OpenAI-compatible server, with /score and /rerank and Whisper transcription.
    """

    option_id = "model.provider.vllm"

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

    async def rerank(self, ctx: Context, request: RerankRequest) -> tuple[RerankScore, ...]:
        self._not_wired()

    async def transcribe(self, ctx: Context, request: TranscriptionRequest) -> Transcription:
        self._not_wired()
