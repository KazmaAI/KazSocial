"""Behaviour: how an account speaks, what it may say, and when it stays quiet.

The organisation declares everything here; the agent invents nothing. A
persona says who the account is, a brand voice how it writes, a stance what
it thinks about a subject (with no stance, the agent has no opinion), a
The governor's rules (subject policies, escalation, quiet hours, blackout
periods, engagement rules, posting caps and crisis mode) are in
``kazsocial.modules.governor.ports``.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/x_api/stance.py`` and ``x_api/reply_style.py``.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.base import Port
from kazsocial.modules.conversations.ports import ConnectedAccountId

PersonaId = NewType("PersonaId", UUID)
BrandVoiceId = NewType("BrandVoiceId", UUID)
StanceId = NewType("StanceId", UUID)
ReplyStyleId = NewType("ReplyStyleId", UUID)
ResponseTemplateId = NewType("ResponseTemplateId", UUID)


class StanceDisclosure(StrEnum):
    """How a declared view may be used."""

    STATE = "state"  # may be said in a reply
    GUIDE_ONLY = "guide_only"  # shapes the tone, never said
    DECLINE = "decline"  # the account does not comment on this subject


class Formality(StrEnum):
    FORMAL = "formal"
    NEUTRAL = "neutral"
    FRIENDLY = "friendly"


class ReplyLength(StrEnum):
    SHORT = "short"
    MEDIUM = "medium"
    THREAD = "thread"


class EmojiPolicy(StrEnum):
    NONE = "none"
    SPARING = "sparing"
    FREE = "free"


class HashtagPolicy(StrEnum):
    NONE = "none"
    APPROVED_ONLY = "approved_only"
    FREE = "free"


class LinkPolicy(StrEnum):
    NONE = "none"
    ALLOWLIST_ONLY = "allowlist_only"
    ANY_SAFE = "any_safe"  # any link the link check passes


class TemplateKind(StrEnum):
    REPLY = "reply"
    HOLDING_STATEMENT = "holding_statement"
    APOLOGY = "apology"
    MOVE_TO_PRIVATE = "move_to_private"
    DISCLAIMER = "disclaimer"
    GREETING = "greeting"  # an occasion's greeting
    CLOSING = "closing"
    AUTOMATION_DISCLOSURE = "automation_disclosure"


class OccasionKind(StrEnum):
    RAMADAN = "ramadan"
    EID_AL_FITR = "eid_al_fitr"
    EID_AL_ADHA = "eid_al_adha"
    DAY_OF_ARAFAH = "day_of_arafah"
    HIJRI_NEW_YEAR = "hijri_new_year"
    NATIONAL_DAY = "national_day"
    PUBLIC_HOLIDAY = "public_holiday"
    MOURNING = "mourning"
    ELECTION = "election"
    CUSTOM = "custom"


# -- how drafts are judged and which language they use (moved from the agent) ----

class DraftKind(StrEnum):
    REPLY = "reply"
    POST = "post"
    THREAD = "thread"
    QUOTE = "quote"
    DM = "dm"
    STAFF_ANSWER = "staff_answer"  # an answer to a member, never published


class ReviewFindingKind(StrEnum):
    OFF_BRAND = "off_brand"
    UNGROUNDED_CLAIM = "ungrounded_claim"
    INVENTED_OPINION = "invented_opinion"  # a view no stance declares
    WRONG_LANGUAGE = "wrong_language"
    TONE = "tone"
    POLICY = "policy"
    TOO_LONG = "too_long"
    MISSING_CITATION = "missing_citation"
    PERSONAL_DATA = "personal_data"
    OTHER = "other"


class ReplyLanguagePolicy(StrEnum):
    """Which language a reply is written in."""

    MATCH_ASKER = "match_asker"
    ACCOUNT_DEFAULT = "account_default"
    ENGLISH = "english"
    ARABIC = "arabic"
    BOTH = "both"


class DialectReplyPolicy(StrEnum):
    """How the agent writes Arabic when the asker writes in a dialect."""

    ALWAYS_MSA = "always_msa"
    LIGHT_GULF = "light_gulf"
    MIRROR_ASKER = "mirror_asker"


@dataclass(frozen=True, slots=True)
class ReviewFinding:
    kind: ReviewFindingKind
    message: str
    severity: str = "medium"  # low, medium, high
    span: tuple[int, int] | None = None


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Persona:
    """Who an account is (``personas``)."""

    __columns__: ClassVar[dict[str, object]] = {
        "version": "updated_at",
        "description": ("description_en", "description_ar"),
        "automation_disclosure": ("automation_disclosure_en", "automation_disclosure_ar")}

    id: PersonaId
    name: str
    description: Bilingual
    account_ids: tuple[ConnectedAccountId, ...] = ()
    brand_voice_id: BrandVoiceId | None = None
    default_language: str = "ar"
    reply_language: ReplyLanguagePolicy = ReplyLanguagePolicy.MATCH_ASKER
    dialect_reply: DialectReplyPolicy = DialectReplyPolicy.ALWAYS_MSA
    formality: Formality = Formality.NEUTRAL
    #: The disclosure an automated account shows, as X's automation rules require.
    automation_disclosure: Bilingual | None = None
    workspace_id: WorkspaceId | None = None
    archived: bool = False
    #: Which stored state this is. A save over an existing record names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class BrandVoice:
    """How the organisation writes (``brand_voices``); a variant may hold for one occasion."""

    __columns__: ClassVar[dict[str, object]] = {
        "version": "updated_at", "guidelines": ("guidelines_en", "guidelines_ar")}

    id: BrandVoiceId
    name: str
    guidelines: Bilingual
    preferred_words: tuple[str, ...] = ()
    avoided_words: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    emoji: EmojiPolicy = EmojiPolicy.SPARING
    hashtags: HashtagPolicy = HashtagPolicy.APPROVED_ONLY
    approved_hashtags: tuple[str, ...] = ()
    links: LinkPolicy = LinkPolicy.ALLOWLIST_ONLY
    link_allowlist: tuple[str, ...] = ()
    signature: str = ""
    occasion: OccasionKind | None = None
    archived: bool = False
    #: Which stored state this is. A save over an existing record names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class Stance:
    """A subject and the view the organisation declared on it (``stances``)."""

    __columns__: ClassVar[dict[str, object]] = {"version": "updated_at", "view": ("view_en", "view_ar")}

    id: StanceId
    subject: str
    terms: tuple[str, ...]  # folded words in both languages that name the subject
    view: Bilingual
    disclosure: StanceDisclosure
    declared_by: MemberId | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    archived: bool = False
    #: Which stored state this is. A save over an existing record names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class ReplyStyle:
    """The shape of a reply (``reply_styles``)."""

    __columns__: ClassVar[dict[str, object]] = {"version": "updated_at", "max_chars": "max_length"}

    id: ReplyStyleId
    name: str
    length: ReplyLength = ReplyLength.SHORT
    formality: Formality = Formality.NEUTRAL
    max_chars: int | None = None
    address_by_name: bool = False
    sign_off: str = ""
    archived: bool = False
    #: Which stored state this is. A save over an existing record names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class ResponseTemplate:
    """A ready text with blanks (``response_templates``); disclaimers are templates too."""

    __columns__: ClassVar[dict[str, object]] = {"version": "updated_at", "text": ("text_en", "text_ar")}

    id: ResponseTemplateId
    kind: TemplateKind
    name: str
    text: Bilingual
    variables: tuple[str, ...] = ()
    occasion: OccasionKind | None = None
    archived: bool = False
    #: Which stored state this is. A save over an existing record names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class Occasion:
    kind: OccasionKind
    name: Bilingual
    start: date
    end: date
    country: str | None = None  # ISO 3166, such as "KW"
    tone_note: Bilingual | None = None
    #: False for a date worked out by calendar arithmetic that depends on a sighting:
    #: it changes nothing until staff confirm it.
    confirmed: bool = True
    id: UUID | None = None
    #: Which stored state this is. A save over an existing record names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class RecordVersion:
    """One version of a behaviour record, and who made it (``behaviour_versions``)."""

    record_kind: str
    record_id: UUID
    version: int
    changed_by: MemberId
    created_at: datetime


@dataclass(frozen=True, slots=True)
class BehaviourProfile:
    """Everything that applies to one account at one time, read in one go."""

    account_id: ConnectedAccountId
    at: datetime
    persona: Persona | None
    voice: BrandVoice | None
    stances: tuple[Stance, ...]
    reply_styles: tuple[ReplyStyle, ...]
    templates: tuple[ResponseTemplate, ...]
    occasions: tuple[Occasion, ...] = ()


# -- ports ------------------------------------------------------------------

class BehaviourStorePort(Port):
    """Personas, voices, stances, policies, styles, templates, rules and quiet times.

    Tables: ``personas``, ``brand_voices``, ``stances``, ``subject_policies``,
    ``reply_styles``, ``response_templates``, ``escalation_rules``,
    ``quiet_hours``, ``blackout_periods``.
    """

    @abstractmethod
    async def profile(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> BehaviourProfile:
        """Everything that applies to *account_id* at *at*."""

    @abstractmethod
    async def personas(self, ctx: Context) -> tuple[Persona, ...]:
        """Every persona."""

    @abstractmethod
    async def save_persona(self, ctx: Context, persona: Persona) -> PersonaId:
        """Add or change a persona."""

    @abstractmethod
    async def brand_voices(self, ctx: Context) -> tuple[BrandVoice, ...]:
        """Every brand voice and its occasion variants."""

    @abstractmethod
    async def save_brand_voice(self, ctx: Context, voice: BrandVoice) -> BrandVoiceId:
        """Add or change a brand voice."""

    @abstractmethod
    async def stances(self, ctx: Context) -> tuple[Stance, ...]:
        """Every declared stance."""

    @abstractmethod
    async def save_stance(self, ctx: Context, stance: Stance) -> StanceId:
        """Declare or change a stance."""

    @abstractmethod
    async def reply_styles(self, ctx: Context) -> tuple[ReplyStyle, ...]:
        """Every reply style."""

    @abstractmethod
    async def save_reply_style(self, ctx: Context, style: ReplyStyle) -> ReplyStyleId:
        """Add or change a reply style."""

    @abstractmethod
    async def response_templates(
        self, ctx: Context, kind: TemplateKind | None
    ) -> tuple[ResponseTemplate, ...]:
        """Every template, or those of one kind."""

    @abstractmethod
    async def save_response_template(self, ctx: Context, template: ResponseTemplate) -> ResponseTemplateId:
        """Add or change a template."""

    @abstractmethod
    async def archive(
        self, ctx: Context, kind: str, record_id: UUID, *, version: str | None = None
    ) -> None:
        """Archive one record of *kind* (a table name above); archived records stop applying."""

    @abstractmethod
    async def versions(self, ctx: Context, kind: str, record_id: UUID) -> tuple[RecordVersion, ...]:
        """The versions of one record, the newest first."""

    @abstractmethod
    async def restore(self, ctx: Context, kind: str, record_id: UUID, version: int) -> None:
        """Make an earlier version current, as a new version."""

    @abstractmethod
    async def confirmed_occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        """The occasions staff confirmed or wrote down, between *start* and *end*."""

    @abstractmethod
    async def save_occasion(self, ctx: Context, occasion_id: UUID, occasion: Occasion) -> UUID:
        """Confirm, add or change an occasion."""


class OccasionSourcePort(Port):
    """Religious, national and custom occasions, for tone and blackouts."""

    @abstractmethod
    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        """The occasions between *start* and *end*."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    DraftKind: {
        DraftKind.REPLY: B("Reply", "رد"),
        DraftKind.POST: B("Post", "منشور"),
        DraftKind.THREAD: B("Thread", "سلسلة"),
        DraftKind.QUOTE: B("Quote", "اقتباس"),
        DraftKind.DM: B("Direct message", "رسالة خاصة"),
        DraftKind.STAFF_ANSWER: B("Answer to a member", "إجابة لأحد الأعضاء"),
    },
    ReviewFindingKind: {
        ReviewFindingKind.OFF_BRAND: B("Off brand", "لا يناسب هوية الجهة"),
        ReviewFindingKind.UNGROUNDED_CLAIM: B("Claim without a source", "ادعاء بلا مصدر"),
        ReviewFindingKind.INVENTED_OPINION: B("Opinion no stance declares", "رأي لا يستند إلى موقف معلن"),
        ReviewFindingKind.WRONG_LANGUAGE: B("Wrong language", "لغة غير مناسبة"),
        ReviewFindingKind.TONE: B("Tone", "النبرة"),
        ReviewFindingKind.POLICY: B("Against a policy", "مخالف لسياسة"),
        ReviewFindingKind.TOO_LONG: B("Too long", "طويل جدًا"),
        ReviewFindingKind.MISSING_CITATION: B("Missing source", "مصدر مفقود"),
        ReviewFindingKind.PERSONAL_DATA: B("Personal data", "بيانات شخصية"),
        ReviewFindingKind.OTHER: B("Other", "أخرى"),
    },
    ReplyLanguagePolicy: {
        ReplyLanguagePolicy.MATCH_ASKER: B("The asker's language", "لغة السائل"),
        ReplyLanguagePolicy.ACCOUNT_DEFAULT: B("The account's language", "لغة الحساب"),
        ReplyLanguagePolicy.ENGLISH: B("English", "الإنجليزية"),
        ReplyLanguagePolicy.ARABIC: B("Arabic", "العربية"),
        ReplyLanguagePolicy.BOTH: B("Both languages", "اللغتان معًا"),
    },
    DialectReplyPolicy: {
        DialectReplyPolicy.ALWAYS_MSA: B("Always Modern Standard", "الفصحى دائمًا"),
        DialectReplyPolicy.LIGHT_GULF: B("Light Gulf", "خليجية خفيفة"),
        DialectReplyPolicy.MIRROR_ASKER: B("Like the asker", "مثل السائل"),
    },
    StanceDisclosure: {
        StanceDisclosure.STATE: B("May be said", "يجوز التصريح به"),
        StanceDisclosure.GUIDE_ONLY: B("Guides the tone only", "يوجّه النبرة فقط"),
        StanceDisclosure.DECLINE: B("No comment", "لا تعليق"),
    },
    Formality: {
        Formality.FORMAL: B("Formal", "رسمي"),
        Formality.NEUTRAL: B("Neutral", "محايد"),
        Formality.FRIENDLY: B("Friendly", "ودود"),
    },
    ReplyLength: {
        ReplyLength.SHORT: B("Short", "قصير"),
        ReplyLength.MEDIUM: B("Medium", "متوسط"),
        ReplyLength.THREAD: B("A thread", "سلسلة"),
    },
    EmojiPolicy: {
        EmojiPolicy.NONE: B("No emoji", "بلا رموز تعبيرية"),
        EmojiPolicy.SPARING: B("A few emoji", "رموز تعبيرية قليلة"),
        EmojiPolicy.FREE: B("Emoji allowed", "الرموز التعبيرية مسموحة"),
    },
    HashtagPolicy: {
        HashtagPolicy.NONE: B("No hashtags", "بلا وسوم"),
        HashtagPolicy.APPROVED_ONLY: B("Approved hashtags only", "الوسوم المعتمدة فقط"),
        HashtagPolicy.FREE: B("Hashtags allowed", "الوسوم مسموحة"),
    },
    LinkPolicy: {
        LinkPolicy.NONE: B("No links", "بلا روابط"),
        LinkPolicy.ALLOWLIST_ONLY: B("Listed sites only", "المواقع المدرجة فقط"),
        LinkPolicy.ANY_SAFE: B("Any link that passes the check", "أي رابط يجتاز الفحص"),
    },
    TemplateKind: {
        TemplateKind.REPLY: B("Reply", "رد"),
        TemplateKind.HOLDING_STATEMENT: B("Holding statement", "بيان مؤقت"),
        TemplateKind.APOLOGY: B("Apology", "اعتذار"),
        TemplateKind.MOVE_TO_PRIVATE: B("Move to a private message", "الانتقال إلى الرسائل الخاصة"),
        TemplateKind.DISCLAIMER: B("Legal disclaimer", "إخلاء مسؤولية"),
        TemplateKind.GREETING: B("Occasion greeting", "تهنئة بمناسبة"),
        TemplateKind.CLOSING: B("Closing", "ختام"),
        TemplateKind.AUTOMATION_DISCLOSURE: B("Automated account notice", "تنويه بأن الحساب آلي"),
    },
    OccasionKind: {
        OccasionKind.RAMADAN: B("Ramadan", "شهر رمضان"),
        OccasionKind.EID_AL_FITR: B("Eid al-Fitr", "عيد الفطر"),
        OccasionKind.EID_AL_ADHA: B("Eid al-Adha", "عيد الأضحى"),
        OccasionKind.DAY_OF_ARAFAH: B("Day of Arafah", "يوم عرفة"),
        OccasionKind.HIJRI_NEW_YEAR: B("Hijri New Year", "رأس السنة الهجرية"),
        OccasionKind.NATIONAL_DAY: B("National Day", "اليوم الوطني"),
        OccasionKind.PUBLIC_HOLIDAY: B("Public holiday", "عطلة رسمية"),
        OccasionKind.MOURNING: B("Mourning", "حداد"),
        OccasionKind.ELECTION: B("Election", "انتخابات"),
        OccasionKind.CUSTOM: B("Other occasion", "مناسبة أخرى"),
    },
}
