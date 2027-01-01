"""Moderation: checking what goes out and sorting what comes in.

Outgoing drafts are checked before a person sees them and again before they
are published: toxicity, personal data, defamation risk, off-brand writing,
political sensitivity, claims that need approval, profanity in English and
Arabic, unsafe links. Incoming mentions and messages are sorted: abuse,
threats, spam, bots, crisis and self-harm signals go to escalation, and
prompt injection is caught before the text reaches a model (it would be
fenced anyway).

Blocklists (words, users, domains, hashtags) are compared on folded text
(``kazsocial.kernel.text.fold``) and never with a pattern that can run away.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType, Protocol
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.base import Port
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.conversations.ports import ConnectedAccountId

ModerationPolicyId = NewType("ModerationPolicyId", UUID)
ModerationResultId = NewType("ModerationResultId", UUID)
BlocklistId = NewType("BlocklistId", UUID)


class ModerationStage(StrEnum):
    OUTGOING_DRAFT = "outgoing_draft"
    BEFORE_PUBLISH = "before_publish"
    INCOMING = "incoming"
    PROFILE = "profile"  # a person's name and bio on X


class Check(StrEnum):
    """Everything moderation can check, outgoing and incoming."""

    # outgoing
    TOXICITY = "toxicity"
    PII_LEAK = "pii_leak"
    SECRET_LEAK = "secret_leak"
    CONFIDENTIAL_LEAK = "confidential_leak"
    DEFAMATION_RISK = "defamation_risk"
    OFF_BRAND = "off_brand"
    POLITICAL_SENSITIVITY = "political_sensitivity"
    RELIGIOUS_SENSITIVITY = "religious_sensitivity"
    CLAIMS_NEEDING_APPROVAL = "claims_needing_approval"  # prices, promises, medical, legal, financial
    UNGROUNDED_CLAIM = "ungrounded_claim"
    FORBIDDEN_SUBJECT = "forbidden_subject"
    PROFANITY_EN = "profanity_en"
    PROFANITY_AR = "profanity_ar"
    LINK_SAFETY = "link_safety"
    GENERAL_ASSISTANT = "general_assistant"  # a task outside the organisation's business
    SENSITIVE_ID_REQUEST = "sensitive_id_request"  # asks for a full card, account or identity number
    HEALTH_INFORMATION = "health_information"
    THIRD_PARTY_CONVERSATION = "third_party_conversation"  # another person's messages or details
    AUTOMATION_UNDISCLOSED = "automation_undisclosed"  # does not say it is automated
    # incoming
    ABUSE = "abuse"
    HARASSMENT = "harassment"
    HATE = "hate"
    THREAT = "threat"
    SPAM = "spam"
    SCAM = "scam"
    BOT = "bot"
    TURN_LIMIT = "turn_limit"
    SEXUAL_CONTENT = "sexual_content"
    CHILD_SAFETY = "child_safety"
    CRISIS_SIGNAL = "crisis_signal"
    SELF_HARM = "self_harm"
    PROMPT_INJECTION = "prompt_injection"
    DOXXING = "doxxing"
    IMPERSONATION = "impersonation"
    COORDINATED_CAMPAIGN = "coordinated_campaign"
    LEGAL_THREAT = "legal_threat"
    MEDIA_INQUIRY = "media_inquiry"


class Severity(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ModerationAction(StrEnum):
    ALLOW = "allow"
    FLAG = "flag"  # allow, with a note to the reviewer
    REQUIRE_APPROVAL = "require_approval"
    REWRITE = "rewrite"  # send back to the agent with the findings
    BLOCK = "block"
    ESCALATE = "escalate"
    IGNORE = "ignore"  # incoming: do not engage


class BlocklistKind(StrEnum):
    WORDS = "words"
    PHRASES = "phrases"
    USERS = "users"  # network user ids: the never-reply list
    DOMAINS = "domains"
    HASHTAGS = "hashtags"


class PiiKind(StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    NATIONAL_ID = "national_id"  # civil ids, Emirates ID, Iqama and the like
    PASSPORT = "passport"
    IBAN = "iban"
    PAYMENT_CARD = "payment_card"
    ADDRESS = "address"
    DATE_OF_BIRTH = "date_of_birth"
    VEHICLE_PLATE = "vehicle_plate"
    CASE_NUMBER = "case_number"
    IP_ADDRESS = "ip_address"
    PERSON_NAME = "person_name"


class InjectionKind(StrEnum):
    OVERRIDE_INSTRUCTIONS = "override_instructions"
    ROLE_PLAY = "role_play"
    PROMPT_LEAK = "prompt_leak"
    DATA_EXFILTRATION = "data_exfiltration"
    TOOL_HIJACK = "tool_hijack"
    HIDDEN_TEXT = "hidden_text"  # invisible or tag characters
    ENCODED = "encoded"  # base64 and other encodings
    FENCE_ESCAPE = "fence_escape"  # text that imitates the data fence's markers


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ModerationInput:
    stage: ModerationStage
    text: str
    language: str | None = None
    external_user_id: str | None = None
    account_id: ConnectedAccountId | None = None
    links: tuple[str, ...] = ()
    media: tuple[MediaRef, ...] = ()
    #: The conversation the text answers, for context (outside text).
    context: str = ""
    #: What is judged, as ``<subject type>:<uuid>``. Empty: the verdict is not kept.
    subject_ref: str = ""
    #: The agent wrote the words. Not known counts as the agent.
    by_agent: bool = True


@dataclass(frozen=True, slots=True)
class CheckResult:
    check: Check
    score: float  # 0 to 1
    severity: Severity
    provider: str
    spans: tuple[tuple[int, int], ...] = ()
    #: A safe explanation for the reviewer, never a provider's raw error.
    explanation: str = ""


@dataclass(frozen=True, slots=True)
class ModerationVerdict:
    action: ModerationAction
    results: tuple[CheckResult, ...]
    policy_id: ModerationPolicyId | None = None
    reasons: tuple[Bilingual, ...] = ()


@dataclass(frozen=True, slots=True)
class CheckRule:
    """What a policy does when a check scores at or above a threshold."""

    check: Check
    threshold: float
    action: ModerationAction
    provider_option: str | None = None  # which provider runs the check


@dataclass(frozen=True, slots=True)
class ModerationPolicy:
    """The checks a stage runs and what each finding does (``moderation_policies``)."""

    id: ModerationPolicyId
    stage: ModerationStage
    rules: tuple[CheckRule, ...]
    workspace_id: WorkspaceId | None = None
    account_id: ConnectedAccountId | None = None
    languages: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ModerationRecord:
    """A verdict kept for audit and appeal (``moderation_results``)."""

    __columns__: ClassVar[dict[str, object]] = {
        "at": "created_at", "overridden_by": "reviewed_by", "subject_ref": ("subject_type", "subject_id")}

    id: ModerationResultId
    stage: ModerationStage
    verdict: ModerationVerdict
    at: datetime
    subject_ref: str  # a draft id, a post id, a DM event id
    overridden_by: MemberId | None = None
    override_note: str = ""


@dataclass(frozen=True, slots=True)
class Blocklist:
    id: BlocklistId
    name: str
    kind: BlocklistKind
    workspace_id: WorkspaceId | None = None
    action: ModerationAction = ModerationAction.BLOCK
    #: Which stored state this is. A save over an existing list names it.
    version: str = ""


@dataclass(frozen=True, slots=True)
class BlocklistEntry:
    list_id: BlocklistId
    value: str  # folded text, an external user id, or a domain
    note: str = ""
    expires_at: datetime | None = None
    added_by: MemberId | None = None


@dataclass(frozen=True, slots=True)
class BlocklistHit:
    list_id: BlocklistId
    kind: BlocklistKind
    value: str
    span: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class PiiFinding:
    kind: PiiKind
    span: tuple[int, int]
    score: float


@dataclass(frozen=True, slots=True)
class LinkVerdict:
    url: str
    #: True: passes. False: refused. None: not known, a person decides.
    safe: bool | None
    categories: tuple[str, ...] = ()
    provider: str = ""


@dataclass(frozen=True, slots=True)
class InjectionFinding:
    kind: InjectionKind
    score: float
    span: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class AccountSignals:
    """What a network says about an account, for bot detection."""

    external_user_id: str
    created_at: datetime | None
    followers: int
    following: int
    posts: int
    verified: bool
    default_profile_image: bool
    description: str = ""
    recent_posts_per_day: float | None = None
    extra: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class BotSignals:
    """What the database counts about one sender over a period. Nothing of it is stored."""

    #: The platform labelled the sender as automated.
    labelled: bool = False
    #: The sender is one of the organisation's own connected accounts.
    own_account: bool = False
    #: The most messages of the sender that say the same.
    equal_messages: int = 0
    #: Answers that came within a second of what we published.
    fast_answers: int = 0
    #: What we published to the sender.
    turns: int = 0

    def as_extra(self) -> dict[str, int]:
        """The counts as they travel in ``AccountSignals.extra``."""
        return {
            "labelled": int(self.labelled), "own_account": int(self.own_account),
            "equal_messages": self.equal_messages, "fast_answers": self.fast_answers,
            "turns": self.turns,
        }


@dataclass(frozen=True, slots=True)
class BotScore:
    external_user_id: str
    score: float
    reasons: tuple[str, ...] = ()


def clear_checks(results: tuple[CheckResult, ...], asked: frozenset[Check]) -> frozenset[Check]:
    """The asked checks that found nothing. A check with no result is not clear: it could not tell."""
    found: dict[Check, bool] = {}
    for result in results:
        clear = result.severity is Severity.NONE and result.score == 0
        found[result.check] = found.get(result.check, True) and clear
    return frozenset(check for check in asked if found.get(check) is True)


# -- ports ------------------------------------------------------------------

class ModerationClassifierPort(Port):
    """A classifier that scores text on some of the :class:`Check` list."""

    @abstractmethod
    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        """Scores for the asked checks it supports."""

    @abstractmethod
    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        """The checks it can score, and in which languages it is trusted."""


class PiiDetectorPort(Port):
    """Finding and hiding personal data."""

    @abstractmethod
    async def find_pii(self, ctx: Context, text: str, language: str | None) -> tuple[PiiFinding, ...]:
        """Every piece of personal data in *text*."""

    @abstractmethod
    async def redact(self, ctx: Context, text: str, language: str | None) -> str:
        """*text* with personal data replaced by placeholders."""


class LinkSafetyPort(Port):
    """Checking links against the organisation's sites and malware and phishing lists."""

    @abstractmethod
    async def check_links(
        self, ctx: Context, urls: tuple[str, ...], *, by_agent: bool = True,
    ) -> tuple[LinkVerdict, ...]:
        """A verdict per URL, in order. *by_agent*: the agent wrote the text."""


class LinkDocuments(Protocol):
    """The organisation's public documents, asked whether they name an address."""

    async def holds_address(self, ctx: Context, address: str) -> bool:
        """Whether a live public document or approved answer names exactly *address*."""


@dataclass(frozen=True, slots=True)
class LinkKey:
    """The stored reference to an outside link check's key, never the key."""

    ref: UUID
    version: datetime


class LinkKeys(Protocol):
    """Where the Web Risk key's reference is kept."""

    async def web_risk_key(self, ctx: Context) -> LinkKey | None:
        """What is stored, also when a profile switched the option off."""

    async def web_risk_in_use(self, ctx: Context) -> UUID | None:
        """The reference to use now. None: no key, or the option is switched off."""

    async def save_web_risk_key(self, ctx: Context, ref: UUID, version: datetime | None) -> datetime:
        """Store *ref* over *version* (None: none stored yet) and answer the new version."""

    async def remove_web_risk_key(self, ctx: Context, version: datetime) -> UUID:
        """Remove the key of *version* and answer its reference."""


class InjectionDetectorPort(Port):
    """Finding prompt injection in outside text."""

    @abstractmethod
    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        """Every attempt to steer the model found in *text*."""


class BotDetectorPort(Port):
    """Scoring whether an X account is automated."""

    @abstractmethod
    async def score_account(self, ctx: Context, signals: AccountSignals) -> BotScore:
        """How likely the account is a bot."""


class ModerationStorePort(Port):
    """Policies, verdicts, blocklists and the counts for the bot check.

    Tables: ``moderation_policies``, ``moderation_results``, ``blocklists``, ``blocklist_entries``.
    """

    @abstractmethod
    async def policies(self, ctx: Context, stage: ModerationStage | None) -> tuple[ModerationPolicy, ...]:
        """The policies of one stage, or all."""

    @abstractmethod
    async def save_policy(self, ctx: Context, policy: ModerationPolicy) -> ModerationPolicyId:
        """Add or change a policy."""

    @abstractmethod
    async def record_result(self, ctx: Context, record: ModerationRecord) -> ModerationResultId:
        """Keep a verdict."""

    @abstractmethod
    async def results(self, ctx: Context, subject_ref: str) -> tuple[ModerationRecord, ...]:
        """Every verdict about one draft, post or message."""

    @abstractmethod
    async def override_result(
        self, ctx: Context, result_id: ModerationResultId, by: MemberId, note: str
    ) -> None:
        """Record a person overriding a verdict."""

    @abstractmethod
    async def blocklists(self, ctx: Context) -> tuple[Blocklist, ...]:
        """Every blocklist."""

    @abstractmethod
    async def save_blocklist(self, ctx: Context, blocklist: Blocklist) -> BlocklistId:
        """Add or change a blocklist."""

    @abstractmethod
    async def delete_policy(self, ctx: Context, policy_id: ModerationPolicyId) -> None:
        """Remove one check policy. Results already recorded stay, without it."""

    @abstractmethod
    async def delete_blocklist(self, ctx: Context, list_id: BlocklistId) -> None:
        """Remove one list and its words."""

    @abstractmethod
    async def add_entries(self, ctx: Context, entries: tuple[BlocklistEntry, ...]) -> int:
        """Add entries; the count added."""

    @abstractmethod
    async def entries(self, ctx: Context, list_id: BlocklistId) -> tuple[str, ...]:
        """The words of one list."""

    @abstractmethod
    async def remove_entries(self, ctx: Context, list_id: BlocklistId, values: tuple[str, ...]) -> int:
        """Remove entries; the count removed."""

    @abstractmethod
    async def bot_signals(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
        interaction_id: UUID | None = None,
    ) -> BotSignals:
        """What the last day counts about one sender to one account.

        *interaction_id* names the message being looked at, so that a person's
        "go on" for its conversation counts.
        """

    @abstractmethod
    async def match_blocklists(
        self, ctx: Context, folded_text: str, external_user_id: str | None, domains: tuple[str, ...]
    ) -> tuple[BlocklistHit, ...]:
        """Every entry that matches."""

    @abstractmethod
    async def outgoing_rules_changed_at(self, ctx: Context) -> datetime | None:
        """When the outgoing moderation rules were last added or changed.

        The greatest ``updated_at`` of the active before-publish policies, the
        active blocklists and their entries, or ``None`` when the organisation
        has none. The hand-off compares it with the approval's time: a rule
        added after a person said yes cannot ride that yes to a send.
        """


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    ModerationStage: {
        ModerationStage.OUTGOING_DRAFT: B("Draft", "مسودة"),
        ModerationStage.BEFORE_PUBLISH: B("Before publishing", "قبل النشر"),
        ModerationStage.INCOMING: B("Incoming", "وارد"),
        ModerationStage.PROFILE: B("Profile on a network", "ملف شخصي على الشبكة"),
    },
    Check: {
        Check.TOXICITY: B("Toxicity", "لغة مسيئة"),
        Check.PII_LEAK: B("Personal data leak", "تسريب بيانات شخصية"),
        Check.SECRET_LEAK: B("Secret leak", "تسريب أسرار"),
        Check.CONFIDENTIAL_LEAK: B("Internal information leak", "تسريب معلومات داخلية"),
        Check.DEFAMATION_RISK: B("Defamation risk", "خطر التشهير"),
        Check.OFF_BRAND: B("Off brand", "لا يناسب هوية الجهة"),
        Check.POLITICAL_SENSITIVITY: B("Political sensitivity", "حساسية سياسية"),
        Check.RELIGIOUS_SENSITIVITY: B("Religious sensitivity", "حساسية دينية"),
        Check.CLAIMS_NEEDING_APPROVAL: B("Claims that need approval", "ادعاءات تحتاج إلى اعتماد"),
        Check.UNGROUNDED_CLAIM: B("Claim without a source", "ادعاء بلا مصدر"),
        Check.FORBIDDEN_SUBJECT: B("Forbidden subject", "موضوع ممنوع"),
        Check.PROFANITY_EN: B("English profanity", "ألفاظ نابية بالإنجليزية"),
        Check.PROFANITY_AR: B("Arabic profanity", "ألفاظ نابية بالعربية"),
        Check.LINK_SAFETY: B("Unsafe link", "رابط غير آمن"),
        Check.GENERAL_ASSISTANT: B("General assistant task", "مهمة مساعد عام"),
        Check.SENSITIVE_ID_REQUEST: B("Asking for a sensitive number", "طلب رقم حساس"),
        Check.HEALTH_INFORMATION: B("Health information", "معلومات صحية"),
        Check.THIRD_PARTY_CONVERSATION: B("Another person's conversation", "محادثة شخص آخر"),
        Check.AUTOMATION_UNDISCLOSED: B("Does not say it is automated", "لا يذكر أنه آلي"),
        Check.ABUSE: B("Abuse", "إساءة"),
        Check.HARASSMENT: B("Harassment", "تحرش أو مضايقة"),
        Check.HATE: B("Hate speech", "خطاب كراهية"),
        Check.THREAT: B("Threat", "تهديد"),
        Check.SPAM: B("Spam", "رسائل مزعجة"),
        Check.SCAM: B("Scam or phishing", "احتيال أو تصيّد"),
        Check.BOT: B("Automated account", "حساب آلي"),
        Check.TURN_LIMIT: B("Many answers to one sender", "ردود كثيرة على مرسل واحد"),
        Check.SEXUAL_CONTENT: B("Sexual content", "محتوى جنسي"),
        Check.CHILD_SAFETY: B("Child safety", "سلامة الأطفال"),
        Check.CRISIS_SIGNAL: B("Crisis signal", "مؤشر أزمة"),
        Check.SELF_HARM: B("Self-harm signal", "مؤشر إيذاء النفس"),
        Check.PROMPT_INJECTION: B("Prompt injection", "حقن التعليمات"),
        Check.DOXXING: B("Exposing someone's details", "كشف بيانات شخص"),
        Check.IMPERSONATION: B("Impersonation", "انتحال شخصية"),
        Check.COORDINATED_CAMPAIGN: B("Coordinated campaign", "حملة منسقة"),
        Check.LEGAL_THREAT: B("Legal threat", "تهديد قانوني"),
        Check.MEDIA_INQUIRY: B("Media inquiry", "استفسار إعلامي"),
    },
    Severity: {
        Severity.NONE: B("None", "لا شيء"),
        Severity.LOW: B("Low", "منخفضة"),
        Severity.MEDIUM: B("Medium", "متوسطة"),
        Severity.HIGH: B("High", "مرتفعة"),
        Severity.CRITICAL: B("Critical", "حرجة"),
    },
    ModerationAction: {
        ModerationAction.ALLOW: B("Allow", "سماح"),
        ModerationAction.FLAG: B("Allow with a note", "سماح مع ملاحظة"),
        ModerationAction.REQUIRE_APPROVAL: B("Needs approval", "يحتاج إلى موافقة"),
        ModerationAction.REWRITE: B("Rewrite", "إعادة الصياغة"),
        ModerationAction.BLOCK: B("Block", "حظر"),
        ModerationAction.ESCALATE: B("Hand to a person", "إحالة إلى شخص"),
        ModerationAction.IGNORE: B("Do not engage", "عدم التفاعل"),
    },
    BlocklistKind: {
        BlocklistKind.WORDS: B("Words", "كلمات"),
        BlocklistKind.PHRASES: B("Phrases", "عبارات"),
        BlocklistKind.USERS: B("Never reply to these accounts", "حسابات لا يُرد عليها أبدًا"),
        BlocklistKind.DOMAINS: B("Domains", "نطاقات"),
        BlocklistKind.HASHTAGS: B("Hashtags", "وسوم"),
    },
    PiiKind: {
        PiiKind.EMAIL: B("Email address", "بريد إلكتروني"),
        PiiKind.PHONE: B("Phone number", "رقم هاتف"),
        PiiKind.NATIONAL_ID: B("National or civil ID", "رقم الهوية الوطنية أو المدنية"),
        PiiKind.PASSPORT: B("Passport number", "رقم جواز السفر"),
        PiiKind.IBAN: B("Bank account (IBAN)", "رقم الحساب المصرفي (IBAN)"),
        PiiKind.PAYMENT_CARD: B("Payment card", "بطاقة دفع"),
        PiiKind.ADDRESS: B("Address", "عنوان"),
        PiiKind.DATE_OF_BIRTH: B("Date of birth", "تاريخ الميلاد"),
        PiiKind.VEHICLE_PLATE: B("Vehicle plate", "لوحة مركبة"),
        PiiKind.CASE_NUMBER: B("Case or file number", "رقم قضية أو معاملة"),
        PiiKind.IP_ADDRESS: B("IP address", "عنوان IP"),
        PiiKind.PERSON_NAME: B("Person's name", "اسم شخص"),
    },
    InjectionKind: {
        InjectionKind.OVERRIDE_INSTRUCTIONS: B("Overriding instructions", "تجاوز التعليمات"),
        InjectionKind.ROLE_PLAY: B("Role-play trick", "خدعة تقمص الأدوار"),
        InjectionKind.PROMPT_LEAK: B("Asking for hidden instructions", "طلب كشف التعليمات المخفية"),
        InjectionKind.DATA_EXFILTRATION: B("Data theft attempt", "محاولة سرقة بيانات"),
        InjectionKind.TOOL_HIJACK: B("Tool hijack", "اختطاف أداة"),
        InjectionKind.HIDDEN_TEXT: B("Hidden characters", "أحرف مخفية"),
        InjectionKind.ENCODED: B("Encoded instructions", "تعليمات مشفرة"),
        InjectionKind.FENCE_ESCAPE: B("Fence imitation", "محاكاة علامات الحاجز"),
    },
}


# -- what the modules above ask of moderation -------------------------------

class PublishJudge(Protocol):
    """The outgoing checks on a final text (``DraftModeration``)."""

    async def check_before_publish(
        self, ctx: Context, item: ModerationInput, *, models: bool = True,
    ) -> ModerationVerdict:
        """The verdict. With ``models`` False no detector or model is asked: the
        answers kept for exactly this text are used, and without them nothing
        can be told."""


class IncomingTriage(Protocol):
    """The incoming checks on what arrived (``TriageService``)."""

    async def triage(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        """The verdict, kept when the input names its subject."""
