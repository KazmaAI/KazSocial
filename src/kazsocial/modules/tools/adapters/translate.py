"""Machine translation.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import (
    ToolCall,
    ToolPort,
    ToolResult,
    ToolSpec,
    Translation,
    TranslationPort,
    TranslationRequest,
)


class DeepLTranslator(Adapter, ToolPort, TranslationPort):
    """Translation: DeepL. Stub: every method raises NotWired.

    The DeepL API (Arabic supported), with glossaries. Tier: safe.
    """

    option_id = "tool.translate.deepl"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        self._not_wired()

    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()


class GoogleTranslator(Adapter, ToolPort, TranslationPort):
    """Translation: Google Cloud. Stub: every method raises NotWired.

    Cloud Translation API v3, with glossaries. Tier: safe.
    """

    option_id = "tool.translate.google"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        self._not_wired()

    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()


class AzureTranslator(Adapter, ToolPort, TranslationPort):
    """Translation: Azure AI Translator. Stub: every method raises NotWired.

    Azure AI Translator (text translation v3), regional endpoints. Tier: safe.
    """

    option_id = "tool.translate.azure"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        self._not_wired()

    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()


class AwsTranslator(Adapter, ToolPort, TranslationPort):
    """Translation: Amazon Translate. Stub: every method raises NotWired.

    Amazon Translate, with custom terminology. Tier: safe.
    """

    option_id = "tool.translate.aws"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        self._not_wired()

    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()


class LibreTranslator(Adapter, ToolPort, TranslationPort):
    """Translation: LibreTranslate (local). Stub: every method raises NotWired.

    A self-hosted LibreTranslate (Argos models) server; nothing leaves the install. Tier: safe.
    """

    option_id = "tool.translate.libretranslate"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        self._not_wired()

    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()


class ModelTranslator(Adapter, ToolPort, TranslationPort):
    """Translation by a model. Stub: every method raises NotWired.

    The tenant's translation route (a ChatModelPort given by wiring). Tier: safe.
    """

    option_id = "tool.translate.model"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        self._not_wired()

    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()
