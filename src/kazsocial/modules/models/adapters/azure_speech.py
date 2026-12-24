"""Azure AI Speech.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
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


class AzureSpeechProvider(Adapter, ModelProviderPort, SpeechToTextPort, TextToSpeechPort):
    """Azure AI Speech. Stub: every method raises NotWired.

    Azure AI Speech: fast and batch transcription and neural voices, with Gulf Arabic locales
    (ar-KW, ar-SA, ar-AE, ar-QA, ar-BH, ar-OM).
    """

    option_id = "model.provider.azure_speech"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def transcribe(self, ctx: Context, request: TranscriptionRequest) -> Transcription:
        self._not_wired()

    async def synthesise(self, ctx: Context, request: SpeechRequest) -> SpeechAudio:
        self._not_wired()

    async def list_voices(self, ctx: Context, language: str | None) -> tuple[Voice, ...]:
        self._not_wired()
