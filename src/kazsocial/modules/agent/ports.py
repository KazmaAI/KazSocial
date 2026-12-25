"""The agent: runs, steps, prompts, languages and the engines that can run a turn.

KazSocial's own loop is a service (``kazsocial.modules.agent.services.runtime``). This port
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
from typing import Any, ClassVar, Final, NewType, Protocol
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.fence import FencedText, FenceSource
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.base import Port
from kazsocial.modules.conversations.ports import ConnectedAccountId, ConversationId
from kazsocial.modules.knowledge.ports import Citation
from kazsocial.modules.models.ports import ChatMessage, ModelRole, ReasoningLevel, TokenUsage
from kazsocial.modules.governor.ports import ToolDecision
from kazsocial.modules.models.ports import ArabicDialect, DetectedLanguage, LanguageDetectorPort
from kazsocial.modules.behaviour.ports import (
    DialectReplyPolicy,
    DraftKind,
    ReplyLanguagePolicy,
    ReviewFinding,
    ReviewFindingKind,
)
from kazsocial.modules.tools.ports import ToolCall, ToolResult, ToolSpec

AgentRunId = NewType("AgentRunId", UUID)
AgentStepId = NewType("AgentStepId", UUID)
PromptId = NewType("PromptId", UUID)
PromptVersionId = NewType("PromptVersionId", UUID)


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


class ReviewVerdict(StrEnum):
    APPROVE = "approve"
    REVISE = "revise"
    REJECT = "reject"
    ESCALATE = "escalate"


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
class TurnLimits:
    """The limits of one turn; the first one reached stops it."""

    max_seconds: float = 120.0
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_cost_micros: int | None = None
    max_steps: int = 12
    max_tool_calls: int = 8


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

    #: A registered flow-trigger id, such as ``flows.interaction``. This module does not import flows.
    trigger: str
    kind: DraftKind
    instructions: str = ""
    outside: tuple[FencedText, ...] = ()
    account_id: ConnectedAccountId | None = None
    #: This product's own id of the conversation, not the network's.
    conversation_id: ConversationId | None = None
    person_id: UUID | None = None  # the audience person, when there is one
    #: What was said in the conversation before this, oldest first: data too.
    history: tuple[FencedText, ...] = ()
    language: str | None = None
    persona_id: UUID | None = None
    prompt_key: str = ""
    limits: TurnLimits = field(default_factory=TurnLimits)
    reasoning: ReasoningLevel = ReasoningLevel.OFF
    requested_by: MemberId | None = None
    #: The message came with a picture, a file or a recording that was not read.
    unseen_attachment: bool = False
    #: The network asks that an automated reply says so.
    disclose: bool = False
    #: ``(ctx, text) -> int`` as the network counts; none counts UTF-16 units.
    text_length: object = None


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
    #: A registered flow-trigger id. This module does not import flows.
    trigger: str
    kind: DraftKind
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    cost_micros: int = 0
    limit_reached: LimitKind | None = None
    prompt_version_id: PromptVersionId | None = None
    account_id: ConnectedAccountId | None = None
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
    #: A registered flow-trigger id, when the query is limited to one.
    trigger: str | None = None
    account_id: ConnectedAccountId | None = None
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
    """``prompt_versions``: one version of a prompt template."""

    __columns__: ClassVar[dict[str, object]] = {
        "system": "system_text", "user": "user_text", "locale": "language",
        "created_by": "author_id", "note": "notes"}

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
    """Another engine that can run a turn instead of KazSocial's own loop.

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

    async def tool_calls(self, ctx: Context, run_id: AgentRunId) -> tuple[dict, ...]:
        """What the run asked each tool for and what came of it, oldest first."""
        not_wired("agent.records.tool_calls")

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
    ReviewVerdict: {
        ReviewVerdict.APPROVE: B("Good to go", "صالحة للنشر"),
        ReviewVerdict.REVISE: B("Needs changes", "تحتاج إلى تعديل"),
        ReviewVerdict.REJECT: B("Reject", "مرفوضة"),
        ReviewVerdict.ESCALATE: B("Hand to a person", "إحالة إلى شخص"),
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


# -- the service other modules use ---------------------------------------------------


class AgentService(Protocol):
    """The agent, as other modules (flows, evaluations) call it."""

    async def run(self, ctx: Context, request: AgentRequest) -> AgentResult:
        """Run one turn to a draft, a question for a person, or a stop."""
        ...
