"""Azure OpenAI.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
    BatchJob,
    BatchPort,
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


class AzureOpenAIProvider(
    Adapter,
    ModelProviderPort,
    ChatModelPort,
    EmbeddingPort,
    SpeechToTextPort,
    TextToSpeechPort,
    ImageGenerationPort,
    BatchPort,
):
    """Azure OpenAI. Stub: every method raises NotWired.

    Azure OpenAI in Azure AI Foundry: deployments per region and data zone, Microsoft Entra ID or
    key sign-in, the same request shapes as OpenAI's API.
    """

    option_id = "model.provider.azure_openai"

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

    async def submit_batch(self, ctx: Context, requests: tuple[ChatRequest, ...]) -> BatchJob:
        self._not_wired()

    async def batch_status(self, ctx: Context, job_id: str) -> BatchJob:
        self._not_wired()

    async def batch_results(self, ctx: Context, job_id: str) -> tuple[ChatResponse | None, ...]:
        self._not_wired()

    async def cancel_batch(self, ctx: Context, job_id: str) -> BatchJob:
        self._not_wired()
