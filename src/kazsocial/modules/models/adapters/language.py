"""Language detectors.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

import re

from kazsocial.kernel.context import Context
from kazsocial.modules.models.ports import DetectedLanguage, LanguageDetectorPort
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.text import fold


_NOT_WORDS = re.compile(r"(?:https?://|www\.)\S+|\S+@\S+|@\w+")
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")
_ARABIC = re.compile("[\u0620-\u064a\u066e-\u06d3]")
_LATIN = re.compile(r"[0-9a-z\u00df-\u024f']+")
#: Letters of Urdu that Arabic does not write.
_NOT_ARABIC_LETTERS = frozenset("\u0679\u0688\u0691\u06ba\u06be\u06c1\u06d2")
_NOT_ARABIC = frozenset(fold(w) for w in (
    "است", "را", "که", "برای", "شما", "این", "می", "نیست", "ہے", "کیا", "آپ"))
_ENGLISH = frozenset("""
    the is are am was were you your yours i my we our they their it this that these those
    what when where why who how which can could would should will do does did have has had
    not and or but for with from about of to at please thanks thank hello hi hey help
    need want price order open opening close hours time today tomorrow yet still any some
    much many there here get got send sent buy cost delivery address phone number
    good great sorry yes work working available service account
    """.split())
_FRANCO_WORDS = frozenset("""
    shlon shlonak shlonik shloon inshallah inshalla mashallah mashalla wallah walla yalla
    habibi habibti shukran marhaba salam alaikum ahlan abgha abghi ashlon wain wein
    bukra bokra mafi mako aywa khalas
    """.split())
#: A digit that stands for an Arabic letter, among letters.
_FRANCO_DIGIT = re.compile(r"[235679][a-z]{2}|[a-z]{2}[235679]$|[a-z][235679][a-z]")
#: A time, a place in a row or a size: "3pm", "2nd", "5kg".
_AMOUNT = re.compile(r"\d+(?:st|nd|rd|th|am|pm|kg|gb|mb|tb|cm|mm)")
_NOT_FRANCO = frozenset(("b2b", "b2c", "p2p", "h2o", "a2z", "mp3", "mp4", "covid19", "win7"))


class ScriptLanguageDetector(Adapter, LanguageDetectorPort):
    """Arabic, English, or not sure, from letters and common words. No model, no service.

    ``und`` is said when it cannot tell: another language, or Arabic written in
    Latin letters. ``zxx`` is said when there is no word at all: a link, a
    number or an emoji. ``mixed`` marks a message in both languages.
    """

    option_id = "model.language.script"

    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        del ctx
        words = [w for w in _WORD.findall(fold(_NOT_WORDS.sub(" ", text)))
                 if any(c.isalpha() for c in w)]
        if not words:
            return DetectedLanguage("zxx", 1.0)
        arabic = [w for w in words if _ARABIC.search(w)]
        latin = [w for w in words if _LATIN.fullmatch(w)]
        script = "Arab" if arabic else "Latn" if latin else ""
        # Persian and Urdu share the letters: their own letters and words give them away.
        if any(c in _NOT_ARABIC_LETTERS for c in text) or any(w in _NOT_ARABIC for w in arabic):
            return DetectedLanguage("und", 0.0, script)
        english = sum(w in _ENGLISH for w in latin)
        has_english = english >= 2 or (english == 1 and len(latin) <= 3)
        if arabic:
            if has_english:
                code = "ar" if len(arabic) >= len(latin) else "en"
                return DetectedLanguage(code, 0.7, script, mixed=True)
            if len(arabic) >= len(latin):
                return DetectedLanguage("ar", 0.9, script)
            return DetectedLanguage("und", 0.0, script)
        if any(_franco(w) for w in latin):
            return DetectedLanguage("und", 0.0, script)
        accented = sum(not w.isascii() for w in latin)
        if has_english and len(latin) == len(words) and accented < english:
            return DetectedLanguage("en", 0.9, script)
        return DetectedLanguage("und", 0.0, script)


def _franco(word: str) -> bool:
    """Arabic written in Latin letters: a digit for a letter, or a well-known word."""
    if word in _FRANCO_WORDS:
        return True
    if word in _NOT_FRANCO or _AMOUNT.fullmatch(word):
        return False
    return _FRANCO_DIGIT.search(word) is not None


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
