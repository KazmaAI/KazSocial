"""Amazon Bedrock.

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
    RerankPort,
    RerankRequest,
    RerankScore,
)


class BedrockProvider(
    Adapter,
    ModelProviderPort,
    ChatModelPort,
    EmbeddingPort,
    RerankPort,
    ImageGenerationPort,
    BatchPort,
):
    """Amazon Bedrock. Stub: every method raises NotWired.

    Bedrock Runtime: Converse and ConverseStream, InvokeModel for Titan and Cohere embeddings,
    Rerank, Nova Canvas images and batch inference; IAM roles and per-region endpoints.
    """

    option_id = "model.provider.aws_bedrock"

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
