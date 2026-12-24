"""Describing pictures.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.tools.ports import (
    ImageDescription,
    ImageDescriptionPort,
    ToolCall,
    ToolPort,
    ToolResult,
    ToolSpec,
)


class ModelImageDescriber(Adapter, ToolPort, ImageDescriptionPort):
    """Describe a picture with a vision model. Stub: every method raises NotWired.

    The tenant's vision route (a ChatModelPort given by wiring). Tier: safe.
    """

    option_id = "tool.image_describe.model"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def describe_image(self, ctx: Context, image: MediaRef, language: str) -> ImageDescription:
        self._not_wired()


class AzureVisionDescriber(Adapter, ToolPort, ImageDescriptionPort):
    """Describe a picture: Azure AI Vision. Stub: every method raises NotWired.

    Azure AI Vision Image Analysis 4.0 (captions, read). Tier: safe.
    """

    option_id = "tool.image_describe.azure"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def describe_image(self, ctx: Context, image: MediaRef, language: str) -> ImageDescription:
        self._not_wired()


class GoogleVisionDescriber(Adapter, ToolPort, ImageDescriptionPort):
    """Describe a picture: Google Cloud Vision. Stub: every method raises NotWired.

    The Cloud Vision API (labels, text detection, safe search). Tier: safe.
    """

    option_id = "tool.image_describe.google"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def describe_image(self, ctx: Context, image: MediaRef, language: str) -> ImageDescription:
        self._not_wired()


class RekognitionDescriber(Adapter, ToolPort, ImageDescriptionPort):
    """Describe a picture: Amazon Rekognition. Stub: every method raises NotWired.

    Amazon Rekognition (labels, text in image, moderation labels). Tier: safe.
    """

    option_id = "tool.image_describe.aws"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def describe_image(self, ctx: Context, image: MediaRef, language: str) -> ImageDescription:
        self._not_wired()
