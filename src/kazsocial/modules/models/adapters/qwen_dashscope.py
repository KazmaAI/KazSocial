"""Qwen through Alibaba Cloud Model Studio (DashScope).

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
    GeneratedImage,
    ImageGenerationPort,
    ImageRequest,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
    RerankPort,
    RerankRequest,
    RerankScore,
    SpeechAudio,
    SpeechRequest,
    SpeechToTextPort,
    TextToSpeechPort,
    Transcription,
    TranscriptionRequest,
    Voice,
)


class QwenDashScopeProvider(
    Adapter,
    ModelProviderPort,
    ChatModelPort,
    EmbeddingPort,
    RerankPort,
    SpeechToTextPort,
    TextToSpeechPort,
    ImageGenerationPort,
):
    """Qwen (Alibaba Cloud Model Studio). Stub: every method raises NotWired.

    The DashScope / Model Studio API (international endpoint, OpenAI-compatible mode): Qwen chat,
    text-embedding, gte-rerank, Paraformer speech recognition, CosyVoice and Wanx images.
    """

    option_id = "model.provider.qwen_dashscope"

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

    async def synthesise(self, ctx: Context, request: SpeechRequest) -> SpeechAudio:
        self._not_wired()

    async def list_voices(self, ctx: Context, language: str | None) -> tuple[Voice, ...]:
        self._not_wired()

    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()

    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()
