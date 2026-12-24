"""Languages: detect the asker's language and dialect, reply in it, translate.

English and Arabic are equals. A reply goes out in the asker's language unless
the persona says otherwise. Gulf dialect is read and understood; the reply's
Arabic register (Modern Standard, light Gulf, or like the asker) is the
persona's choice. Every comparison of text uses ``kazsocial.kernel.text.fold``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.behaviour.ports import DialectReplyPolicy, ReplyLanguagePolicy
from kazsocial.modules.models.ports import DetectedLanguage, LanguageDetectorPort
from kazsocial.modules.agent.ports import DialectPort, DialectReading
from kazsocial.modules.tools.ports import TranslationPort


class LanguageService:
    """Language detection, reply language, translation and dialect handling."""

    def __init__(
        self, detector: LanguageDetectorPort, dialect: DialectPort, translator: TranslationPort
    ) -> None:
        self._detector = detector
        self._dialect = dialect
        self._translator = translator

    async def detect(self, ctx: Context, text: str) -> DetectedLanguage:
        """The language (and Arabic dialect) of *text*."""
        not_wired("agent.language.detect")

    async def reply_language(
        self, ctx: Context, asker: DetectedLanguage, policy: ReplyLanguagePolicy, account_default: str
    ) -> str:
        """The language a reply is written in."""
        not_wired("agent.language.reply_in_asker_language")

    async def translate(self, ctx: Context, text: str, target: str) -> str:
        """*text* in *target*, for a reviewer who reads the other language."""
        not_wired("agent.language.translate")

    async def read_dialect(self, ctx: Context, text: str) -> DialectReading:
        """The dialect of *text* and its dialect words."""
        not_wired("agent.dialect.read")

    async def standardise(self, ctx: Context, text: str) -> str:
        """A Modern Standard reading of *text*, for search and checks; the original is kept."""
        not_wired("agent.dialect.standardise")

    async def reply_register(
        self, ctx: Context, reading: DialectReading, policy: DialectReplyPolicy
    ) -> DialectReplyPolicy:
        """How the Arabic of this reply is written."""
        not_wired("agent.dialect.reply_register")
