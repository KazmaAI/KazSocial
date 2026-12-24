"""Personal data detectors.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import PiiDetectorPort, PiiFinding


class PatternPiiDetector(Adapter, PiiDetectorPort):
    """Personal data patterns. Stub: every method raises NotWired.

    Gulf civil and national ids, IBAN with its checksum, cards with Luhn, phones; linear patterns
    only.
    """

    option_id = "moderation.pii.patterns"

    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        self._not_wired()

    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        self._not_wired()


class PresidioPiiDetector(Adapter, PiiDetectorPort):
    """Microsoft Presidio. Stub: every method raises NotWired.

    Presidio analyzer and anonymizer in process, with custom Arabic recognizers.
    """

    option_id = "moderation.pii.presidio"

    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        self._not_wired()

    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        self._not_wired()


class AzureLanguagePiiDetector(Adapter, PiiDetectorPort):
    """Azure AI Language PII. Stub: every method raises NotWired.

    The PII detection API.
    """

    option_id = "moderation.pii.azure_language"

    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        self._not_wired()

    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        self._not_wired()


class AwsComprehendPiiDetector(Adapter, PiiDetectorPort):
    """Amazon Comprehend PII. Stub: every method raises NotWired.

    DetectPiiEntities.
    """

    option_id = "moderation.pii.aws_comprehend"

    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        self._not_wired()

    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        self._not_wired()


class GoogleDlpPiiDetector(Adapter, PiiDetectorPort):
    """Google Sensitive Data Protection. Stub: every method raises NotWired.

    The Cloud DLP inspect and de-identify API.
    """

    option_id = "moderation.pii.google_dlp"

    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        self._not_wired()

    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        self._not_wired()
