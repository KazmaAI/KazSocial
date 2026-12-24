"""Stability AI.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
    GeneratedImage,
    ImageGenerationPort,
    ImageRequest,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
)


class StabilityProvider(Adapter, ModelProviderPort, ImageGenerationPort):
    """Stability AI. Stub: every method raises NotWired.

    The Stability AI REST API: image generation and editing.
    """

    option_id = "model.provider.stability"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()

    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()
