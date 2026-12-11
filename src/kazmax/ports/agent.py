"""The agent: runs, steps, prompts, languages and the engines that can run a turn.

KazmaX's own loop is a service (``kazmax.services.agent.runtime``). This port
holds what the loop records and reads, and the contracts it can hand a turn
to: another agent engine, a prompt registry, a language detector and a
dialect reader.

Every piece of outside text (a mention, a post, a page, a document, a tool's
output, memory read back) travels as :class:`FencedText`: it is data, it
reaches a model inside the data fence, and it is never followed as an
instruction (docs/03-lessons.md, lesson 2).
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual, Locale
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.ids import MemberId
from kazmax.kernel.base import Port
from kazmax.ports.knowledge import Citation
from kazmax.modules.models.ports import ChatMessage, ModelRole, ReasoningLevel, TokenUsage
from kazmax.ports.tools import ToolCall, ToolDecision, ToolResult, ToolSpec
from kazmax.ports.x import XAccountId

AgentRunId = NewType("AgentRunId", UUID)
AgentStepId = NewType("AgentStepId", UUID)
PromptId = NewType("PromptId", UUID)
PromptVersionId = NewType("PromptVersionId", UUID)


class RunTrigger(StrEnum):
    """What started a run."""

    MENTION = "mention"
    DM = "dm"
    SCHEDULED_POST = "scheduled_post"
    CAMPAIGN = "campaign"
    MEMBER_REQUEST = "member_request"  # a member asked in a chat app or the admin app
    API = "api"
    EVALUATION = "evaluation"
    REPLAY = "replay"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    LIMIT_REACHED = "limit_reached"
    ESCALATED = "escalated"


class StepKind(StrEnum):
    MODEL_CALL = "model_call"
    TOOL_CALL = "tool_call"
    MEMORY_READ = "memory_read"
    KNOWLEDGE_READ = "knowledge_read"
    LANGUAGE = "language"
    INJECTION_SCREEN = "injection_screen"
    REVIEW = "review"
    GROUNDING_CHECK = "grounding_check"
    MODERATION = "moderation"
    ESCALATION = "escalation"


class LimitKind(StrEnum):
    """The limits of one turn."""

    TIME = "time"
    INPUT_TOKENS = "input_tokens"
    OUTPUT_TOKENS = "output_tokens"
    COST = "cost"
    STEPS = "steps"
    TOOL_CALLS = "tool_calls"


class DraftKind(StrEnum):
    REPLY = "reply"
    POST = "post"
    THREAD = "thread"
    QUOTE = "quote"
    DM = "dm"
    STAFF_ANSWER = "staff_answer"  # an answer to a member, never published


class ReviewVerdict(StrEnum):
    APPROVE = "approve"
    REVISE = "revise"
    REJECT = "reject"
    ESCALATE = "escalate"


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


class FenceSource(StrEnum):
    """Where a piece of outside text came from."""

    X_POST = "x_post"
    X_MENTION = "x_mention"
    X_DM = "x_dm"
    X_PROFILE = "x_profile"
    WEB_PAGE = "web_page"
    SEARCH_RESULT = "search_result"
    DOCUMENT = "document"
    KNOWLEDGE = "knowledge"
    MEMORY = "memory"
    TOOL_RESULT = "tool_result"
    MCP = "mcp"
    CHAT_ATTACHMENT = "chat_attachment"
    TICKET = "ticket"
    CRM = "crm"


class ReplyLanguagePolicy(StrEnum):
    """Which language a reply is written in."""

    MATCH_ASKER = "match_asker"
    ACCOUNT_DEFAULT = "account_default"
    ENGLISH = "english"
    ARABIC = "arabic"
    BOTH = "both"


class ArabicDialect(StrEnum):
    MSA = "msa"
    GULF = "gulf"
    KUWAITI = "kuwaiti"
    SAUDI = "saudi"
    EMIRATI = "emirati"
    QATARI = "qatari"
    BAHRAINI = "bahraini"
    OMANI = "omani"
    IRAQI = "iraqi"
    YEMENI = "yemeni"
    LEVANTINE = "levantine"
    EGYPTIAN = "egyptian"
    SUDANESE = "sudanese"
    MAGHREBI = "maghrebi"
    UNKNOWN = "unknown"


class DialectReplyPolicy(StrEnum):
    """How the agent writes Arabic when the asker writes in a dialect."""

    ALWAYS_MSA = "always_msa"
    LIGHT_GULF = "light_gulf"
    MIRROR_ASKER = "mirror_asker"


class PromptState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    EXPERIMENT = "experiment"  # an A/B variant with a share of the traffic
    RETIRED = "retired"


class ContextSectionKind(StrEnum):
    """The parts of a model's context, in the order they are kept when space runs out."""

    SYSTEM = "system"
    POLICY = "policy"
    PERSONA = "persona"
    STANCES = "stances"
    INSTRUCTIONS = "instructions"
    CONVERSATION = "conversation"
    MEMORY = "memory"
    KNOWLEDGE = "knowledge"
    TOOLS = "tools"
    EXAMPLES = "examples"


class AgentEventKind(StrEnum):
    STARTED = "started"
    STEP = "step"
    TEXT = "text"
    TOOL_CALL = "tool_call"
    APPROVAL_NEEDED = "approval_needed"
    DRAFT = "draft"
    FINISHED = "finished"
    FAILED = "failed"


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class FencedText:
    """Outside text, carried as data. It is never an instruction and never the organisation's word."""

    source: FenceSource
    text: str
    origin: str | None = None  # a post id, a URL, a document id
    language: str | None = None


@dataclass(frozen=True, slots=True)
class TurnLimits:
    """The limits of one turn; the first one reached stops it."""

    max_seconds: float = 120.0
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_cost_micros: int | None = None
    max_steps: int = 12
    max_tool_calls: int = 8


@dataclass(frozen=True, slots=True)
class DetectedLanguage:
    code: str  # BCP 47, such as "ar" or "en"
    confidence: float
    script: str = ""  # ISO 15924, such as "Arab" or "Latn"
    dialect: ArabicDialect | None = None
    mixed: bool = False  # more than one language in the text


@dataclass(frozen=True, slots=True)
class DialectReading:
    dialect: ArabicDialect
    confidence: float
    #: Dialect words found, each with its Modern Standard meaning.
    terms: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class AgentRequest:
    """What one run is asked to do.

    ``instructions`` come from the organisation (a member, a schedule, a
    campaign) and are trusted. Everything in ``outside`` is data.
    """

    trigger: RunTrigger
    kind: DraftKind
    instructions: str = ""
    outside: tuple[FencedText, ...] = ()
    x_account_id: XAccountId | None = None
    conversation_id: str | None = None  # the X conversation
    person_id: UUID | None = None  # the audience person, when there is one
    language: str | None = None
    persona_id: UUID | None = None
    prompt_key: str = ""
    limits: TurnLimits = field(default_factory=TurnLimits)
    reasoning: ReasoningLevel = ReasoningLevel.OFF
    requested_by: MemberId | None = None


@dataclass(frozen=True, slots=True)
class DraftOutput:
    """A draft in a fixed shape (structured draft output)."""

    kind: DraftKind
    text: str
    language: str
    citations: tuple[Citation, ...] = ()
    confidence: float = 0.0
    needs_human: bool = False
    escalation_reason: str | None = None
    #: Why the agent wrote it this way: internal, shown to reviewers, never posted.
    rationale: str = ""
    thread_parts: tuple[str, ...] = ()
    alternatives: tuple[str, ...] = ()
    template_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ReviewFinding:
    kind: ReviewFindingKind
    message: str
    severity: str = "medium"  # low, medium, high
    span: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class DraftReview:
    """The reviewer agent's critique of a draft."""

    verdict: ReviewVerdict
    findings: tuple[ReviewFinding, ...] = ()
    revised_text: str | None = None


@dataclass(frozen=True, slots=True)
class ClaimCheck:
    claim: str
    supported: bool
    citations: tuple[Citation, ...] = ()


@dataclass(frozen=True, slots=True)
class GroundingReport:
    """Whether every factual claim of a draft is backed by knowledge."""

    grounded: bool
    claims: tuple[ClaimCheck, ...] = ()


@dataclass(frozen=True, slots=True)
class AgentRun:
    id: AgentRunId
    trigger: RunTrigger
    kind: DraftKind
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    cost_micros: int = 0
    limit_reached: LimitKind | None = None
    prompt_version_id: PromptVersionId | None = None
    x_account_id: XAccountId | None = None
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class AgentStep:
    id: AgentStepId
    run_id: AgentRunId
    kind: StepKind
    started_at: datetime
    finished_at: datetime | None = None
    #: A safe summary for people: never a secret, never raw outside text.
    summary: str = ""
    usage: TokenUsage | None = None
    model: str | None = None
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class RunQuery:
    status: RunStatus | None = None
    trigger: RunTrigger | None = None
    x_account_id: XAccountId | None = None
    since: datetime | None = None
    limit: int = 50
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class AgentResult:
    run: AgentRun
    draft: DraftOutput | None = None
    review: DraftReview | None = None
    grounding: GroundingReport | None = None


@dataclass(frozen=True, slots=True)
class ResumeInput:
    """A person's decision that lets a waiting run go on."""

    approved: bool
    decided_by: MemberId
    edited_text: str | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class AgentEvent:
    kind: AgentEventKind
    run_id: AgentRunId
    at: datetime
    data: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PromptTemplate:
    id: PromptId
    key: str  # such as "reply.mention"
    title: Bilingual
    role: ModelRole
    description: str = ""


@dataclass(frozen=True, slots=True)
class PromptVersion:
    """One version of a prompt template (``prompt_versions``)."""

    id: PromptVersionId
    prompt_id: PromptId
    version: int
    system: str
    user: str
    state: PromptState
    locale: Locale | None = None  # None: one text for both languages
    variables: tuple[str, ...] = ()
    traffic_percent: int = 100
    created_at: datetime | None = None
    created_by: MemberId | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    version_id: PromptVersionId
    messages: tuple[ChatMessage, ...]


@dataclass(frozen=True, slots=True)
class ExperimentOutcome:
    """How a prompt version fared: the base of an A/B decision."""

    version_id: PromptVersionId
    runs: int
    approved: int
    edited: int
    rejected: int
    mean_score: float | None = None


# -- ports ------------------------------------------------------------------

class AgentEnginePort(Port):
    """Another engine that can run a turn instead of KazmaX's own loop.

    It gets the same tools, through the same registry and approvals, and its
    result is recorded the same way.
    """

    @abstractmethod
    async def run_agent(
        self, ctx: Context, request: AgentRequest, tools: tuple[ToolSpec, ...]
    ) -> AgentResult:
        """Run one turn to a draft, a question for a person, or a stop."""

    @abstractmethod
    async def resume_agent(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        """Go on after a person decided."""

    @abstractmethod
    async def cancel_agent(self, ctx: Context, run_id: AgentRunId) -> None:
        """Stop a run."""

    @abstractmethod
    async def agent_events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        """The run's events as they happen."""


class AgentRecordPort(Port):
    """Runs, steps and tool calls (``agent_runs``, ``agent_steps``, ``tool_calls``)."""

    @abstractmethod
    async def start_run(self, ctx: Context, run: AgentRun) -> AgentRunId:
        """Record a run's start."""

    @abstractmethod
    async def record_step(self, ctx: Context, step: AgentStep) -> AgentStepId:
        """Record one step."""

    @abstractmethod
    async def record_tool_call(
        self,
        ctx: Context,
        run_id: AgentRunId,
        call: ToolCall,
        decision: ToolDecision,
        result: ToolResult | None,
    ) -> None:
        """Record a tool call, the registry's decision and the result."""

    @abstractmethod
    async def finish_run(self, ctx: Context, run: AgentRun) -> None:
        """Record how a run ended."""

    @abstractmethod
    async def get_run(self, ctx: Context, run_id: AgentRunId) -> AgentRun:
        """One run."""

    @abstractmethod
    async def run_steps(self, ctx: Context, run_id: AgentRunId) -> tuple[AgentStep, ...]:
        """A run's steps, in order."""

    @abstractmethod
    async def find_runs(self, ctx: Context, query: RunQuery) -> tuple[AgentRun, ...]:
        """Runs that match *query*, newest first."""


class PromptRegistryPort(Port):
    """Versioned prompt templates (``prompts``, ``prompt_versions``)."""

    @abstractmethod
    async def prompts(self, ctx: Context) -> tuple[PromptTemplate, ...]:
        """Every prompt template."""

    @abstractmethod
    async def prompt_versions(self, ctx: Context, key: str) -> tuple[PromptVersion, ...]:
        """Every version of one template, newest first."""

    @abstractmethod
    async def live_versions(self, ctx: Context, key: str, locale: Locale) -> tuple[PromptVersion, ...]:
        """The active version and any experiment, with their traffic shares."""

    @abstractmethod
    async def save_prompt_version(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        """Add a version; versions are never changed in place."""

    @abstractmethod
    async def set_prompt_state(
        self, ctx: Context, version_id: PromptVersionId, state: PromptState, traffic_percent: int
    ) -> None:
        """Activate, retire, or start an experiment with a share of the traffic."""


class LanguageDetectorPort(Port):
    """Which language a text is written in."""

    @abstractmethod
    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        """The language of *text*, with the Arabic dialect when it reads one."""


class DialectPort(Port):
    """Reading Arabic dialects, the Gulf's first."""

    @abstractmethod
    async def read_dialect(self, ctx: Context, text: str) -> DialectReading:
        """The dialect of *text* and the dialect words in it."""

    @abstractmethod
    async def to_standard(self, ctx: Context, text: str) -> str:
        """*text* with dialect words in Modern Standard Arabic, for search and checks.

        The asker's own words are kept as they wrote them; this copy is only read.
        """


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    RunTrigger: {
        RunTrigger.MENTION: B("A mention", "إشارة"),
        RunTrigger.DM: B("A direct message", "رسالة خاصة"),
        RunTrigger.SCHEDULED_POST: B("A scheduled post", "منشور مجدول"),
        RunTrigger.CAMPAIGN: B("A campaign", "حملة"),
        RunTrigger.MEMBER_REQUEST: B("A member's request", "طلب من أحد الأعضاء"),
        RunTrigger.API: B("The API", "واجهة البرمجة"),
        RunTrigger.EVALUATION: B("An evaluation", "تقييم"),
        RunTrigger.REPLAY: B("A replay", "إعادة تشغيل"),
    },
    RunStatus: {
        RunStatus.QUEUED: B("Queued", "في الانتظار"),
        RunStatus.RUNNING: B("Running", "قيد التنفيذ"),
        RunStatus.WAITING_FOR_APPROVAL: B("Waiting for approval", "بانتظار الموافقة"),
        RunStatus.DONE: B("Done", "مكتمل"),
        RunStatus.FAILED: B("Failed", "فشل"),
        RunStatus.CANCELLED: B("Cancelled", "أُلغي"),
        RunStatus.LIMIT_REACHED: B("Stopped at a limit", "توقف عند حدّ"),
        RunStatus.ESCALATED: B("Handed to a person", "أُحيل إلى شخص"),
    },
    StepKind: {
        StepKind.MODEL_CALL: B("Model call", "طلب إلى نموذج"),
        StepKind.TOOL_CALL: B("Tool call", "استدعاء أداة"),
        StepKind.MEMORY_READ: B("Memory read", "قراءة من الذاكرة"),
        StepKind.KNOWLEDGE_READ: B("Knowledge read", "قراءة من المعرفة"),
        StepKind.LANGUAGE: B("Language check", "فحص اللغة"),
        StepKind.INJECTION_SCREEN: B("Injection screen", "فحص حقن التعليمات"),
        StepKind.REVIEW: B("Review", "مراجعة"),
        StepKind.GROUNDING_CHECK: B("Grounding check", "التحقق من الاستناد إلى المصادر"),
        StepKind.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        StepKind.ESCALATION: B("Escalation", "تصعيد"),
    },
    LimitKind: {
        LimitKind.TIME: B("Time", "الوقت"),
        LimitKind.INPUT_TOKENS: B("Input tokens", "رموز الإدخال"),
        LimitKind.OUTPUT_TOKENS: B("Output tokens", "رموز الإخراج"),
        LimitKind.COST: B("Cost", "التكلفة"),
        LimitKind.STEPS: B("Steps", "الخطوات"),
        LimitKind.TOOL_CALLS: B("Tool calls", "استدعاءات الأدوات"),
    },
    DraftKind: {
        DraftKind.REPLY: B("Reply", "رد"),
        DraftKind.POST: B("Post", "منشور"),
        DraftKind.THREAD: B("Thread", "سلسلة"),
        DraftKind.QUOTE: B("Quote", "اقتباس"),
        DraftKind.DM: B("Direct message", "رسالة خاصة"),
        DraftKind.STAFF_ANSWER: B("Answer to a member", "إجابة لأحد الأعضاء"),
    },
    ReviewVerdict: {
        ReviewVerdict.APPROVE: B("Good to go", "صالحة للنشر"),
        ReviewVerdict.REVISE: B("Needs changes", "تحتاج إلى تعديل"),
        ReviewVerdict.REJECT: B("Reject", "مرفوضة"),
        ReviewVerdict.ESCALATE: B("Hand to a person", "إحالة إلى شخص"),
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
    FenceSource: {
        FenceSource.X_POST: B("Post on X", "منشور على X"),
        FenceSource.X_MENTION: B("Mention on X", "إشارة على X"),
        FenceSource.X_DM: B("Direct message on X", "رسالة خاصة على X"),
        FenceSource.X_PROFILE: B("Profile on X", "ملف شخصي على X"),
        FenceSource.WEB_PAGE: B("Web page", "صفحة ويب"),
        FenceSource.SEARCH_RESULT: B("Search result", "نتيجة بحث"),
        FenceSource.DOCUMENT: B("Document", "مستند"),
        FenceSource.KNOWLEDGE: B("Knowledge", "المعرفة"),
        FenceSource.MEMORY: B("Memory", "الذاكرة"),
        FenceSource.TOOL_RESULT: B("Tool result", "نتيجة أداة"),
        FenceSource.MCP: B("MCP server", "خادم MCP"),
        FenceSource.CHAT_ATTACHMENT: B("Chat attachment", "مرفق محادثة"),
        FenceSource.TICKET: B("Support ticket", "تذكرة دعم"),
        FenceSource.CRM: B("CRM record", "سجل في نظام العملاء"),
    },
    ReplyLanguagePolicy: {
        ReplyLanguagePolicy.MATCH_ASKER: B("The asker's language", "لغة السائل"),
        ReplyLanguagePolicy.ACCOUNT_DEFAULT: B("The account's language", "لغة الحساب"),
        ReplyLanguagePolicy.ENGLISH: B("English", "الإنجليزية"),
        ReplyLanguagePolicy.ARABIC: B("Arabic", "العربية"),
        ReplyLanguagePolicy.BOTH: B("Both languages", "اللغتان معًا"),
    },
    ArabicDialect: {
        ArabicDialect.MSA: B("Modern Standard Arabic", "العربية الفصحى المعاصرة"),
        ArabicDialect.GULF: B("Gulf Arabic", "اللهجة الخليجية"),
        ArabicDialect.KUWAITI: B("Kuwaiti", "اللهجة الكويتية"),
        ArabicDialect.SAUDI: B("Saudi", "اللهجة السعودية"),
        ArabicDialect.EMIRATI: B("Emirati", "اللهجة الإماراتية"),
        ArabicDialect.QATARI: B("Qatari", "اللهجة القطرية"),
        ArabicDialect.BAHRAINI: B("Bahraini", "اللهجة البحرينية"),
        ArabicDialect.OMANI: B("Omani", "اللهجة العُمانية"),
        ArabicDialect.IRAQI: B("Iraqi", "اللهجة العراقية"),
        ArabicDialect.YEMENI: B("Yemeni", "اللهجة اليمنية"),
        ArabicDialect.LEVANTINE: B("Levantine", "اللهجة الشامية"),
        ArabicDialect.EGYPTIAN: B("Egyptian", "اللهجة المصرية"),
        ArabicDialect.SUDANESE: B("Sudanese", "اللهجة السودانية"),
        ArabicDialect.MAGHREBI: B("Maghrebi", "اللهجة المغاربية"),
        ArabicDialect.UNKNOWN: B("Unknown", "غير معروفة"),
    },
    DialectReplyPolicy: {
        DialectReplyPolicy.ALWAYS_MSA: B("Always Modern Standard", "الفصحى دائمًا"),
        DialectReplyPolicy.LIGHT_GULF: B("Light Gulf", "خليجية خفيفة"),
        DialectReplyPolicy.MIRROR_ASKER: B("Like the asker", "مثل السائل"),
    },
    PromptState: {
        PromptState.DRAFT: B("Draft", "مسودة"),
        PromptState.ACTIVE: B("Active", "مفعّلة"),
        PromptState.EXPERIMENT: B("In an A/B test", "ضمن اختبار مقارنة"),
        PromptState.RETIRED: B("Retired", "موقوفة"),
    },
    ContextSectionKind: {
        ContextSectionKind.SYSTEM: B("System", "النظام"),
        ContextSectionKind.POLICY: B("Policies", "السياسات"),
        ContextSectionKind.PERSONA: B("Persona", "الشخصية"),
        ContextSectionKind.STANCES: B("Stances", "المواقف"),
        ContextSectionKind.INSTRUCTIONS: B("Instructions", "التعليمات"),
        ContextSectionKind.CONVERSATION: B("Conversation", "المحادثة"),
        ContextSectionKind.MEMORY: B("Memory", "الذاكرة"),
        ContextSectionKind.KNOWLEDGE: B("Knowledge", "المعرفة"),
        ContextSectionKind.TOOLS: B("Tools", "الأدوات"),
        ContextSectionKind.EXAMPLES: B("Examples", "الأمثلة"),
    },
    AgentEventKind: {
        AgentEventKind.STARTED: B("Started", "بدأ"),
        AgentEventKind.STEP: B("Step", "خطوة"),
        AgentEventKind.TEXT: B("Text", "نص"),
        AgentEventKind.TOOL_CALL: B("Tool call", "استدعاء أداة"),
        AgentEventKind.APPROVAL_NEEDED: B("Approval needed", "يلزم الحصول على موافقة"),
        AgentEventKind.DRAFT: B("Draft ready", "المسودة جاهزة"),
        AgentEventKind.FINISHED: B("Finished", "انتهى"),
        AgentEventKind.FAILED: B("Failed", "فشل"),
    },
}
