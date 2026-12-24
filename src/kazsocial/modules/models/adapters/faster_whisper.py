"""Speech to text inside KazSocial, with no server.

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
    SpeechToTextPort,
    Transcription,
    TranscriptionRequest,
)


class FasterWhisperProvider(Adapter, ModelProviderPort, SpeechToTextPort):
    """Local speech to text (faster-whisper). Stub: every method raises NotWired.

    The faster-whisper library (CTranslate2) in process; Arabic and English.
    """

    option_id = "model.provider.faster_whisper"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def transcribe(self, ctx: Context, request: TranscriptionRequest) -> Transcription:
        self._not_wired()
