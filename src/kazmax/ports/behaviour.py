"""Behaviour: how an account speaks, what it may say, and when it stays quiet.

The organisation declares everything here; the agent invents nothing. A
persona says who the account is, a brand voice how it writes, a stance what
it thinks about a subject (with no stance, the agent has no opinion), a
subject policy whether a subject is allowed, needs care or is forbidden.
Escalation rules hand a conversation to a person. Quiet hours, blackout
periods, posting caps and crisis mode decide when nothing is posted.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/x_api/stance.py`` and ``x_api/reply_style.py``.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any, Final, NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.ids import MemberId, WorkspaceId
from kazmax.ports.agent import DialectReplyPolicy, ReplyLanguagePolicy
from kazmax.kernel.base import Port
from kazmax.ports.x import XAccountId

PersonaId = NewType("PersonaId", UUID)
BrandVoiceId = NewType("BrandVoiceId", UUID)
StanceId = NewType("StanceId", UUID)
SubjectPolicyId = NewType("SubjectPolicyId", UUID)
ReplyStyleId = NewType("ReplyStyleId", UUID)
ResponseTemplateId = NewType("ResponseTemplateId", UUID)
EscalationRuleId = NewType("EscalationRuleId", UUID)
EscalationId = NewType("EscalationId", UUID)
QuietHoursId = NewType("QuietHoursId", UUID)
BlackoutPeriodId = NewType("BlackoutPeriodId", UUID)


class SubjectLevel(StrEnum):
    ALLOWED = "allowed"
    CAREFUL = "careful"  # every draft on it goes to a person
    FORBIDDEN = "forbidden"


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
    MOVE_TO_DM = "move_to_dm"
    DISCLAIMER = "disclaimer"
    GREETING = "greeting"  # an occasion's greeting
    CLOSING = "closing"
    AUTOMATION_DISCLOSURE = "automation_disclosure"


class EscalationTrigger(StrEnum):
    COMPLAINT = "complaint"
    LEGAL = "legal"
    CRISIS = "crisis"
    VIP = "vip"
    THREAT = "threat"
    SELF_HARM = "self_harm"
    MEDIA_INQUIRY = "media_inquiry"
    OFFICIAL_INQUIRY = "official_inquiry"  # a regulator or another government body
    DATA_REQUEST = "data_request"  # a privacy request made on X
    REPEATED_CONTACT = "repeated_contact"
    SENTIMENT_SPIKE = "sentiment_spike"
    NO_ANSWER = "no_answer"  # no stance, no knowledge: the agent must not guess


class EscalationState(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class QuietAction(StrEnum):
    HOLD = "hold"  # draft, hold until the quiet time ends
    DRAFT_ONLY = "draft_only"  # draft for a person, never post on its own
    SKIP = "skip"


class BlackoutReason(StrEnum):
    NATIONAL_MOURNING = "national_mourning"
    SENSITIVE_DATE = "sensitive_date"
    ELECTION_SILENCE = "election_silence"
    CRISIS = "crisis"
    CUSTOM = "custom"


class CrisisLevel(StrEnum):
    NONE = "none"
    WATCH = "watch"  # every reply needs approval
    ACTIVE = "active"  # holding statements only; campaigns paused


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


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Persona:
    """Who an account is (``personas``)."""

    id: PersonaId
    name: str
    description: Bilingual
    x_account_ids: tuple[XAccountId, ...] = ()
    brand_voice_id: BrandVoiceId | None = None
    default_language: str = "ar"
    reply_language: ReplyLanguagePolicy = ReplyLanguagePolicy.MATCH_ASKER
    dialect_reply: DialectReplyPolicy = DialectReplyPolicy.ALWAYS_MSA
    formality: Formality = Formality.NEUTRAL
    #: The disclosure an automated account shows, as X's automation rules require.
    automation_disclosure: Bilingual | None = None
    workspace_id: WorkspaceId | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class BrandVoice:
    """How the organisation writes (``brand_voices``); a variant may hold for one occasion."""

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


@dataclass(frozen=True, slots=True)
class Stance:
    """A subject and the view the organisation declared on it (``stances``)."""

    id: StanceId
    subject: str
    terms: tuple[str, ...]  # folded words in both languages that name the subject
    view: Bilingual
    disclosure: StanceDisclosure
    declared_by: MemberId | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class SubjectPolicy:
    """Whether a subject is allowed, needs care, or is forbidden (``subject_policies``)."""

    id: SubjectPolicyId
    subject: str
    terms: tuple[str, ...]
    level: SubjectLevel
    note: Bilingual | None = None
    applies_to_incoming: bool = True
    applies_to_outgoing: bool = True
    archived: bool = False


@dataclass(frozen=True, slots=True)
class ReplyStyle:
    """The shape of a reply (``reply_styles``)."""

    id: ReplyStyleId
    name: str
    length: ReplyLength = ReplyLength.SHORT
    formality: Formality = Formality.NEUTRAL
    max_chars: int | None = None
    address_by_name: bool = False
    sign_off: str = ""
    archived: bool = False


@dataclass(frozen=True, slots=True)
class ResponseTemplate:
    """A ready text with blanks (``response_templates``); disclaimers are templates too."""

    id: ResponseTemplateId
    kind: TemplateKind
    name: str
    text: Bilingual
    variables: tuple[str, ...] = ()
    occasion: OccasionKind | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class EscalationRule:
    """When a conversation goes to a person (``escalation_rules``)."""

    id: EscalationRuleId
    trigger: EscalationTrigger
    route_to_role: str
    priority: int = 0
    conditions: Mapping[str, str] = field(default_factory=dict)
    hold_reply: bool = True  # nothing is posted until a person acts
    respond_within_minutes: int | None = None
    holding_template_id: ResponseTemplateId | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class Escalation:
    """One conversation handed to a person."""

    id: EscalationId
    trigger: EscalationTrigger
    state: EscalationState
    raised_at: datetime
    reason: str
    x_account_id: XAccountId | None = None
    x_user_id: str | None = None
    x_post_id: str | None = None
    rule_id: EscalationRuleId | None = None
    assignee: MemberId | None = None
    resolved_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class QuietHours:
    """Times an account does not post on its own (``quiet_hours``)."""

    id: QuietHoursId
    weekdays: tuple[int, ...]  # 0 is Monday
    start: time
    end: time
    time_zone: str
    action: QuietAction = QuietAction.HOLD
    x_account_id: XAccountId | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class BlackoutPeriod:
    """Dates when nothing is posted (``blackout_periods``)."""

    id: BlackoutPeriodId
    reason: BlackoutReason
    start: datetime
    end: datetime
    note: Bilingual | None = None
    x_account_ids: tuple[XAccountId, ...] = ()  # empty: every account of the workspace
    allow_essential: bool = True  # public-safety information may still go out
    archived: bool = False


@dataclass(frozen=True, slots=True)
class EngagementRules:
    """Who an account answers at all."""

    x_account_id: XAccountId
    verified_only: bool = False
    min_followers: int = 0
    min_account_age_days: int = 0
    ignore_suspected_bots: bool = True
    languages: tuple[str, ...] = ()  # empty: any language
    max_replies_per_person_per_day: int | None = None
    answer_replies_to_replies: bool = True


@dataclass(frozen=True, slots=True)
class PostingCaps:
    """How often an account may post."""

    x_account_id: XAccountId
    posts_per_hour: int | None = None
    posts_per_day: int | None = None
    replies_per_hour: int | None = None
    replies_per_day: int | None = None
    dms_per_day: int | None = None
    min_gap_minutes: int = 0


@dataclass(frozen=True, slots=True)
class CrisisMode:
    workspace_id: WorkspaceId
    level: CrisisLevel
    since: datetime | None = None
    declared_by: MemberId | None = None
    holding_template_id: ResponseTemplateId | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class Occasion:
    kind: OccasionKind
    name: Bilingual
    start: date
    end: date
    country: str | None = None  # ISO 3166, such as "KW"
    tone_note: Bilingual | None = None


@dataclass(frozen=True, slots=True)
class BehaviourProfile:
    """Everything that applies to one account at one time, read in one go."""

    x_account_id: XAccountId
    at: datetime
    persona: Persona | None
    voice: BrandVoice | None
    stances: tuple[Stance, ...]
    subject_policies: tuple[SubjectPolicy, ...]
    reply_styles: tuple[ReplyStyle, ...]
    templates: tuple[ResponseTemplate, ...]
    escalation_rules: tuple[EscalationRule, ...]
    quiet_hours: tuple[QuietHours, ...]
    blackouts: tuple[BlackoutPeriod, ...]
    engagement: EngagementRules | None
    caps: PostingCaps | None
    crisis: CrisisMode | None
    occasions: tuple[Occasion, ...] = ()


# -- ports ------------------------------------------------------------------

class BehaviourStorePort(Port):
    """Personas, voices, stances, policies, styles, templates, rules and quiet times.

    Tables: ``personas``, ``brand_voices``, ``stances``, ``subject_policies``,
    ``reply_styles``, ``response_templates``, ``escalation_rules``,
    ``quiet_hours``, ``blackout_periods``.
    """

    @abstractmethod
    async def profile(self, ctx: Context, x_account_id: XAccountId, at: datetime) -> BehaviourProfile:
        """Everything that applies to *x_account_id* at *at*."""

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
    async def subject_policies(self, ctx: Context) -> tuple[SubjectPolicy, ...]:
        """Every subject policy."""

    @abstractmethod
    async def save_subject_policy(self, ctx: Context, policy: SubjectPolicy) -> SubjectPolicyId:
        """Add or change a subject policy."""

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
    async def escalation_rules(self, ctx: Context) -> tuple[EscalationRule, ...]:
        """Every escalation rule."""

    @abstractmethod
    async def save_escalation_rule(self, ctx: Context, rule: EscalationRule) -> EscalationRuleId:
        """Add or change an escalation rule."""

    @abstractmethod
    async def quiet_hours(self, ctx: Context) -> tuple[QuietHours, ...]:
        """Every quiet-hours rule."""

    @abstractmethod
    async def save_quiet_hours(self, ctx: Context, quiet: QuietHours) -> QuietHoursId:
        """Add or change quiet hours."""

    @abstractmethod
    async def blackout_periods(self, ctx: Context, since: datetime | None) -> tuple[BlackoutPeriod, ...]:
        """Blackout periods that end after *since*, or all of them."""

    @abstractmethod
    async def save_blackout_period(self, ctx: Context, period: BlackoutPeriod) -> BlackoutPeriodId:
        """Add or change a blackout period."""

    @abstractmethod
    async def archive(self, ctx: Context, kind: str, record_id: UUID) -> None:
        """Archive one record of *kind* (a table name above); archived records stop applying."""

    @abstractmethod
    async def engagement_rules(self, ctx: Context, x_account_id: XAccountId) -> EngagementRules | None:
        """Who the account answers."""

    @abstractmethod
    async def save_engagement_rules(self, ctx: Context, rules: EngagementRules) -> None:
        """Set who the account answers."""

    @abstractmethod
    async def posting_caps(self, ctx: Context, x_account_id: XAccountId) -> PostingCaps | None:
        """How often the account may post."""

    @abstractmethod
    async def save_posting_caps(self, ctx: Context, caps: PostingCaps) -> None:
        """Set how often the account may post."""

    @abstractmethod
    async def crisis_mode(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        """The workspace's crisis level."""

    @abstractmethod
    async def set_crisis_mode(self, ctx: Context, mode: CrisisMode) -> None:
        """Change the workspace's crisis level."""

    @abstractmethod
    async def raise_escalation(self, ctx: Context, escalation: Escalation) -> EscalationId:
        """Record a conversation handed to a person."""

    @abstractmethod
    async def update_escalation(
        self, ctx: Context, escalation_id: EscalationId, state: EscalationState, assignee: MemberId | None
    ) -> None:
        """Acknowledge, assign, resolve or dismiss an escalation."""

    @abstractmethod
    async def escalations(self, ctx: Context, state: EscalationState | None) -> tuple[Escalation, ...]:
        """Escalations in *state*, or all of them, newest first."""


class OccasionSourcePort(Port):
    """Religious, national and custom occasions, for tone and blackouts."""

    @abstractmethod
    async def occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        """The occasions between *start* and *end*."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    SubjectLevel: {
        SubjectLevel.ALLOWED: B("Allowed", "مسموح"),
        SubjectLevel.CAREFUL: B("Careful: a person approves", "بحذر: يعتمده شخص"),
        SubjectLevel.FORBIDDEN: B("Forbidden", "ممنوع"),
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
        TemplateKind.MOVE_TO_DM: B("Move to direct messages", "الانتقال إلى الرسائل الخاصة"),
        TemplateKind.DISCLAIMER: B("Legal disclaimer", "إخلاء مسؤولية"),
        TemplateKind.GREETING: B("Occasion greeting", "تهنئة بمناسبة"),
        TemplateKind.CLOSING: B("Closing", "ختام"),
        TemplateKind.AUTOMATION_DISCLOSURE: B("Automated account notice", "تنويه بأن الحساب آلي"),
    },
    EscalationTrigger: {
        EscalationTrigger.COMPLAINT: B("Complaint", "شكوى"),
        EscalationTrigger.LEGAL: B("Legal matter", "مسألة قانونية"),
        EscalationTrigger.CRISIS: B("Crisis", "أزمة"),
        EscalationTrigger.VIP: B("Important person", "شخصية مهمة"),
        EscalationTrigger.THREAT: B("Threat", "تهديد"),
        EscalationTrigger.SELF_HARM: B("Risk of self-harm", "خطر إيذاء النفس"),
        EscalationTrigger.MEDIA_INQUIRY: B("Media inquiry", "استفسار إعلامي"),
        EscalationTrigger.OFFICIAL_INQUIRY: B("Official inquiry", "استفسار رسمي"),
        EscalationTrigger.DATA_REQUEST: B("Personal data request", "طلب بيانات شخصية"),
        EscalationTrigger.REPEATED_CONTACT: B("Repeated contact", "تواصل متكرر"),
        EscalationTrigger.SENTIMENT_SPIKE: B("Sudden negative mood", "موجة استياء مفاجئة"),
        EscalationTrigger.NO_ANSWER: B("No approved answer", "لا توجد إجابة معتمدة"),
    },
    EscalationState: {
        EscalationState.OPEN: B("Open", "مفتوح"),
        EscalationState.ACKNOWLEDGED: B("Acknowledged", "تم الاستلام"),
        EscalationState.RESOLVED: B("Resolved", "تمت المعالجة"),
        EscalationState.DISMISSED: B("Dismissed", "تم التجاهل"),
    },
    QuietAction: {
        QuietAction.HOLD: B("Hold until later", "التأجيل إلى ما بعد"),
        QuietAction.DRAFT_ONLY: B("Draft only", "مسودة فقط"),
        QuietAction.SKIP: B("Skip", "التخطي"),
    },
    BlackoutReason: {
        BlackoutReason.NATIONAL_MOURNING: B("National mourning", "حداد وطني"),
        BlackoutReason.SENSITIVE_DATE: B("Sensitive date", "تاريخ حساس"),
        BlackoutReason.ELECTION_SILENCE: B("Election silence", "الصمت الانتخابي"),
        BlackoutReason.CRISIS: B("Crisis", "أزمة"),
        BlackoutReason.CUSTOM: B("Other reason", "سبب آخر"),
    },
    CrisisLevel: {
        CrisisLevel.NONE: B("Normal", "الوضع الطبيعي"),
        CrisisLevel.WATCH: B("Watch: every reply approved", "مراقبة: اعتماد كل رد"),
        CrisisLevel.ACTIVE: B("Crisis: holding statements only", "أزمة: البيانات المؤقتة فقط"),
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
