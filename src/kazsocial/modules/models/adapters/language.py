"""Language detectors.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.models.ports import DetectedLanguage, LanguageDetectorPort
from kazsocial.kernel.base import Adapter


class ScriptLanguageDetector(Adapter, LanguageDetectorPort):
    """Language by script. Stub: every method raises NotWired.

    No model: counts Arabic and Latin letters (kazsocial.kernel.text.direction_of_text) and reads mixed
    text; the fallback that always works offline.
    """

    option_id = "model.language.script"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        self._not_wired()


class FastTextLanguageDetector(Adapter, LanguageDetectorPort):
    """fastText language identification. Stub: every method raises NotWired.

    fastText's lid.176 model in process (fasttext); shipped in offline images.
    """

    option_id = "model.language.fasttext"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        self._not_wired()


class LinguaLanguageDetector(Adapter, LanguageDetectorPort):
    """Lingua language detection. Stub: every method raises NotWired.

    The lingua-language-detector library in process; strong on short texts.
    """

    option_id = "model.language.lingua"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        self._not_wired()


class Cld3LanguageDetector(Adapter, LanguageDetectorPort):
    """CLD3 language detection. Stub: every method raises NotWired.

    Google's Compact Language Detector 3 (gcld3) in process.
    """

    option_id = "model.language.cld3"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        self._not_wired()


class ModelLanguageDetector(Adapter, LanguageDetectorPort):
    """Language and dialect by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring), with structured output.
    """

    option_id = "model.language.model"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        self._not_wired()
