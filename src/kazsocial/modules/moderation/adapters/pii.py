"""Personal data detectors.

``PatternPiiDetector`` works with the standard library only. The others are
stubs: each port method raises ``NotWired`` with the class's option id.
"""

from __future__ import annotations

import ipaddress
import re

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.text import fold
from kazsocial.modules.moderation.adapters._shadow import shadow
from kazsocial.modules.moderation.ports import ENUM_TITLES, PiiDetectorPort, PiiFinding, PiiKind


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def _civil_id_kw(digits: str) -> bool:
    """Kuwait's civil id: the twelfth digit is its check digit."""
    weights = (2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    total = sum(weight * int(char) for weight, char in zip(weights, digits))
    return 11 - total % 11 == int(digits[-1])


def _iban_length(compact: str, ends: set[int]) -> int:
    """The longest start of *compact*, ending at one of *ends*, that passes mod 97, or 0."""
    for length in sorted((end for end in ends if 15 <= end <= 34), reverse=True):
        moved = compact[4:length] + compact[:4]
        if int("".join(str(int(char, 36)) for char in moved)) % 97 == 1:
            return length
    return 0


def _after(words: tuple[str, ...], value: str) -> re.Pattern[str]:
    """*value* (group 1) named by one of *words*, for numbers with no check digit of their own."""
    named = "|".join(re.escape(fold(word)) for word in words)
    gap = r"[\s:#=.,،-]{0,4}"
    return re.compile(rf"(?:{named})(?:{gap}(?:is|no\.?|number|رقم|هو)){{0,2}}{gap}({value})")


# Every pattern is bounded, so none can run away on a long text.
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}")
_IBAN = re.compile(r"(?<![a-z0-9])[a-z]{2}\d{2}(?:[ -]?[a-z0-9]){11,30}")
_CARD = re.compile(r"(?<![\d+])\d(?:[ -]?\d){12,18}(?!\d)")
_EMIRATES_ID = re.compile(r"(?<!\d)784[ -]?\d{4}[ -]?\d{7}[ -]?\d(?!\d)")
_SAUDI_ID = re.compile(r"(?<!\d)[12]\d{9}(?!\d)")
_KUWAIT_ID = re.compile(r"(?<!\d)[1-3]\d{11}(?!\d)")
_PHONES = (
    re.compile(r"(?<![\w+])(?:\+|00)\d(?:[ -]?\d){7,14}(?!\d)"),
    re.compile(r"(?<![\d+])05\d(?:[ -]?\d){7}(?!\d)"),  # Saudi and Emirati mobiles
    re.compile(r"(?<![\d+])[3-9]\d{3}[ -]?\d{4}(?!\d)"),  # the eight-digit Gulf numbers
)
_IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)")
_IPV6 = re.compile(r"(?<![\w:])[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}(?![\w:])")
_NAMED = (
    (PiiKind.NATIONAL_ID, _after((
        "civil id", "civil number", "national id", "id number", "iqama", "emirates id", "qid", "cpr",
        "الرقم المدني", "البطاقة المدنية", "الهوية", "الإقامة", "الرقم الشخصي", "الرقم الوطني",
    ), r"\d[\d -]{4,18}\d")),
    (PiiKind.PHONE, _after(
        ("phone", "mobile", "هاتف", "جوال", "موبايل", "تلفون"), r"\d[\d -]{4,16}\d")),
    (PiiKind.PASSPORT, _after(("passport", "جواز السفر", "جواز"), r"[a-z]{0,2}\d{6,9}")),
    (PiiKind.DATE_OF_BIRTH, _after(
        ("date of birth", "dob", "born", "تاريخ الميلاد", "مواليد"),
        r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}|(?:19|20)\d\d|\d{1,2} [^\W\d]{3,12},? \d{4}")),
    (PiiKind.VEHICLE_PLATE, _after(
        ("plate number", "number plate", "license plate", "plate", "رقم اللوحة", "لوحة"),
        r"(?:[^\W\d]{1,3}[ -]?)?\d{1,7}")),
    (PiiKind.CASE_NUMBER, _after(
        ("case number", "case no", "case", "file number", "reference number", "رقم القضية",
         "القضية رقم", "رقم المعاملة", "رقم الملف"),
        r"\d[\d/-]{2,20}\d")),
)


def _digits(value: str) -> str:
    return "".join(char for char in value if char.isdigit())


def _matches(text: str):
    """``(kind, start, end, score)`` of every finding in the folded *text*."""
    for match in _EMAIL.finditer(text):
        yield PiiKind.EMAIL, *match.span(), 1.0
    for match in _IBAN.finditer(text):
        compact = [(place, char) for place, char in enumerate(match.group()) if char.isalnum()]
        # A number ends where a group does: before a space or at the end.
        ends = {
            count for count, (place, _) in enumerate(compact, 1)
            if not match.group()[place + 1:place + 2].isalnum()
        }
        length = _iban_length("".join(char for _, char in compact), ends)
        if length:
            yield PiiKind.IBAN, match.start(), match.start() + compact[length - 1][0] + 1, 1.0
    for kind, pattern, check in (
        (PiiKind.PAYMENT_CARD, _CARD, _luhn), (PiiKind.NATIONAL_ID, _EMIRATES_ID, _luhn),
        (PiiKind.NATIONAL_ID, _SAUDI_ID, _luhn), (PiiKind.NATIONAL_ID, _KUWAIT_ID, _civil_id_kw),
    ):
        for match in pattern.finditer(text):
            if check(_digits(match.group())):
                yield kind, *match.span(), 1.0
    for pattern in _PHONES:
        for match in pattern.finditer(text):
            yield PiiKind.PHONE, *match.span(), 0.7
    for pattern in (_IPV4, _IPV6):
        for match in pattern.finditer(text):
            try:
                ipaddress.ip_address(match.group())
            except ValueError:
                continue
            yield PiiKind.IP_ADDRESS, *match.span(), 1.0
    for kind, pattern in _NAMED:
        for match in pattern.finditer(text):
            yield kind, *match.span(1), 0.8


class PatternPiiDetector(Adapter, PiiDetectorPort):
    """Personal data found by rule, in English and Arabic, with either kind of digits.

    Emails, IBANs (mod 97), cards (Luhn), Emirati and Saudi ids (Luhn), Kuwaiti
    civil ids (their check digit), IP addresses, phones, and the numbers a word
    names: other ids, passports, dates of birth, plates and case numbers. It does
    not find names or postal addresses.
    """

    option_id = "moderation.pii.patterns"

    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        del ctx, language
        folded, places = shadow(text)
        found = {
            (places[start], places[end - 1] + 1, kind): score
            for kind, start, end, score in sorted(_matches(folded), key=lambda item: item[3])
        }
        return tuple(
            PiiFinding(kind, (start, end), score)
            for (start, end, kind), score in sorted(found.items())
        )

    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        arabic = (
            language.casefold().startswith("ar") if language
            else any("\u0600" <= char <= "\u06ff" for char in text)
        )
        merged: list[tuple[int, int, PiiKind]] = []
        for item in await self.find_pii(ctx, text, language):
            start, end = item.span
            if merged and start < merged[-1][1]:
                first, last, kind = merged[-1]
                merged[-1] = (first, max(last, end), kind)
            else:
                merged.append((start, end, item.kind))
        for start, end, kind in reversed(merged):
            title = ENUM_TITLES[PiiKind][kind]
            text = f"{text[:start]}[{title.ar if arabic else title.en}]{text[end:]}"
        return text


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
