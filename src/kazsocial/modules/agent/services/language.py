"""Languages: detect the asker's language and dialect, reply in it, translate.

English and Arabic are equals. A reply goes out in the asker's language unless
the persona says otherwise. A dialect we cannot read is answered in Modern
Standard Arabic. Every comparison of text uses ``kazsocial.kernel.text.fold``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.agent.ports import DialectPort, DialectReading
from kazsocial.modules.behaviour.ports import DialectReplyPolicy, ReplyLanguagePolicy
from kazsocial.modules.models.ports import ArabicDialect, DetectedLanguage, LanguageDetectorPort
from kazsocial.modules.tools.ports import TranslationPort, TranslationRequest

_LOW = 0.5


class LanguageService:
    """Language detection, reply language, translation and dialect handling."""

    def __init__(
        self, detector: LanguageDetectorPort, dialect: DialectPort, translator: TranslationPort,
    ) -> None:
        self._detector = detector
        self._dialect = dialect
        self._translator = translator

    async def detect(self, ctx: Context, text: str) -> DetectedLanguage:
        """The language (and Arabic dialect) of *text*."""
        return await self._detector.detect_language(ctx, text)

    async def reply_language(
        self, ctx: Context, asker: DetectedLanguage, policy: ReplyLanguagePolicy, account_default: str,
    ) -> str:
        """The language a reply is written in."""
        del ctx
        if policy is ReplyLanguagePolicy.ENGLISH:
            return "en"
        if policy is ReplyLanguagePolicy.ARABIC:
            return "ar"
        if policy is ReplyLanguagePolicy.BOTH:
            return "both"
        if policy is ReplyLanguagePolicy.ACCOUNT_DEFAULT:
            return account_default or "en"
        code = (asker.code or "").lower()
        if code.startswith("ar"):
            return "ar"
        if code.startswith("en"):
            return "en"
        return account_default or "en"

    async def translate(self, ctx: Context, text: str, target: str) -> str:
        """*text* in *target*, for a reviewer who reads the other language."""
        result = await self._translator.translate(ctx, TranslationRequest(text=text, target=target))
        return result.text

    async def read_dialect(self, ctx: Context, text: str) -> DialectReading:
        """The dialect of *text* and its dialect words."""
        return await self._dialect.read_dialect(ctx, text)

    async def standardise(self, ctx: Context, text: str) -> str:
        """A Modern Standard reading of *text*, for search and checks; the original is kept."""
        return await self._dialect.to_standard(ctx, text)

    async def reply_register(
        self, ctx: Context, reading: DialectReading, policy: DialectReplyPolicy,
    ) -> DialectReplyPolicy:
        """How the Arabic of this reply is written."""
        del ctx
        unknown = reading.dialect is ArabicDialect.UNKNOWN or reading.confidence < _LOW
        if policy is DialectReplyPolicy.MIRROR_ASKER and unknown:
            return DialectReplyPolicy.ALWAYS_MSA
        return policy
