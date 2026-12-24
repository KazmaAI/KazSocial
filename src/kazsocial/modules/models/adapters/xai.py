"""xAI.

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
    GeneratedImage,
    ImageGenerationPort,
    ImageRequest,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
)


class XAIProvider(Adapter, ModelProviderPort, ChatModelPort, ImageGenerationPort):
    """xAI Grok. Stub: every method raises NotWired.

    The xAI API (OpenAI-compatible): Grok chat, tool use and image generation.
    """

    option_id = "model.provider.xai"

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

    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()

    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()
