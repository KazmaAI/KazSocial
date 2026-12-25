"""Language detectors.

The script detector works. Every other class is a stub until it is wired: each port
method raises ``NotWired`` with the class's option id.
"""

from __future__ import annotations

import re

from kazsocial.kernel.context import Context
from kazsocial.modules.models.ports import DetectedLanguage, LanguageDetectorPort
from kazsocial.kernel.base import Adapter

_ARABIC = re.compile("[\u0621-\u064a\u0671-\u06d3]")
#: A run of letters of one script; an Arabic word keeps its vowel marks.
_WORD = re.compile("[\u0621-\u065f\u0670-\u06d3]+|[A-Za-z\u00c0-\u024f]+")
#: Addresses and handles say nothing about the language a person writes.
_ADDRESS = re.compile(r"(?:https?://|www\.)\S+|\S*@\S+")
#: A second language counts from this many words: fewer is a name or a product.
_SECOND = 3
#: Words that show Latin text is English. None is a common word of French, German or Spanish.
_ENGLISH = frozenset(
    "the and is are be to of at for from with you your we our i it this that not yes do does did "
    "can will have has please thank thanks hello hi when what where who how why open see write "
    "read there here if my they she opens call".split())


class ScriptLanguageDetector(Adapter, LanguageDetectorPort):
    """Arabic or English by the letters. No model, no network.

    Counts the words written in Arabic and in Latin letters, and says when both are
    there; the fallback that always works offline.
    """

    option_id = "model.language.script"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        """The script most words are in. Latin with no English word, and no words, give ``""``."""
        return self.read(text)

    @staticmethod
    def code_of(text: str) -> str:
        """``ar``, ``en`` or ``""``, with no tenant and no model."""
        return ScriptLanguageDetector.read(text).code

    @staticmethod
    def read(text: str) -> DetectedLanguage:
        words = _WORD.findall(_ADDRESS.sub(" ", text))
        arabic = sum(1 for word in words if _ARABIC.match(word))
        latin = len(words) - arabic
        if not words:
            return DetectedLanguage("", 0.0)
        is_arabic = arabic > latin or (arabic == latin and _ARABIC.match(words[0]) is not None)
        most, least = (arabic, latin) if is_arabic else (latin, arabic)
        english = not is_arabic and any(word.lower() in _ENGLISH for word in words)
        return DetectedLanguage(
            "ar" if is_arabic else "en" if english else "", most / len(words),
            "Arab" if is_arabic else "Latn",
            mixed=least >= _SECOND and least * 4 >= len(words))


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
