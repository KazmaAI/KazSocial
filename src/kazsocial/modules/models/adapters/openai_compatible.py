"""Any OpenAI-compatible model endpoint.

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
    SpeechAudio,
    SpeechRequest,
    SpeechToTextPort,
    TextToSpeechPort,
    Transcription,
    TranscriptionRequest,
    Voice,
)


class OpenAICompatibleProvider(
    Adapter,
    ModelProviderPort,
    ChatModelPort,
    EmbeddingPort,
    SpeechToTextPort,
    TextToSpeechPort,
    ImageGenerationPort,
):
    """Any OpenAI-compatible endpoint. Stub: every method raises NotWired.

    The OpenAI-compatible HTTP API (/v1/chat/completions, /v1/embeddings, /v1/audio, /v1/images)
    that gateways and servers such as LiteLLM, SGLang and LocalAI serve. Port from Kazma's
    kazma-core/kazma_core/provider_adapters.py.
    """

    option_id = "model.provider.openai_compatible"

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
