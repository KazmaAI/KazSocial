"""Models: every model provider KazSocial can call, and the roles a model plays.

There is one port per capability (chat, embeddings, reranking, speech to
text, text to speech, images, batch) and a catalogue port every provider
answers. A provider adapter implements the capability ports its API offers.

Choosing a model for a role per tenant, falling back when it fails, budgets
and token accounting are the model gateway's work
(``kazsocial.modules.models.services.model_gateway``). The gateway speaks these same
ports, so anything that needs "a model" takes a :class:`ChatModelPort` and
never knows which provider answered.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/provider_adapters.py`` (the OpenAI-compatible layer).
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.base import Port
from kazsocial.modules.security.ports import SecretRef

ModelProviderId = NewType("ModelProviderId", UUID)
ModelRouteId = NewType("ModelRouteId", UUID)
ModelBudgetId = NewType("ModelBudgetId", UUID)
SpendReservationId = NewType("SpendReservationId", UUID)


class ModelRole(StrEnum):
    """The jobs a model does. Each tenant routes each role to a model of its choice."""

    DRAFTING = "drafting"
    REPLYING = "replying"
    CLASSIFICATION = "classification"
    EMBEDDINGS = "embeddings"
    RERANKING = "reranking"
    MODERATION = "moderation"
    TRANSLATION = "translation"
    VISION = "vision"
    SPEECH_TO_TEXT = "speech_to_text"
    TEXT_TO_SPEECH = "text_to_speech"
    IMAGE_GENERATION = "image_generation"
    SUMMARISATION = "summarisation"
    EXTRACTION = "extraction"  # memory facts from a conversation
    REVIEWING = "reviewing"  # the reviewer agent that critiques drafts
    JUDGING = "judging"  # evaluation judges
    AGENT = "agent"  # planning and tool use in the agent loop
    OCR = "ocr"  # reading text in images and scans


class ModelCapability(StrEnum):
    """What a model can do, as its provider declares it."""

    CHAT = "chat"
    STREAMING = "streaming"
    TOOL_CALLING = "tool_calling"
    STRUCTURED_OUTPUT = "structured_output"
    JSON_MODE = "json_mode"
    VISION_INPUT = "vision_input"
    AUDIO_INPUT = "audio_input"
    FILE_INPUT = "file_input"
    EMBEDDINGS = "embeddings"
    RERANKING = "reranking"
    MODERATION = "moderation"
    SPEECH_TO_TEXT = "speech_to_text"
    TEXT_TO_SPEECH = "text_to_speech"
    IMAGE_GENERATION = "image_generation"
    PROMPT_CACHING = "prompt_caching"
    REASONING = "reasoning"
    BATCH = "batch"
    TOKEN_COUNTING = "token_counting"


class ReasoningLevel(StrEnum):
    """How much a reasoning model thinks before it answers."""

    OFF = "off"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    MAXIMUM = "maximum"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class PartKind(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    FILE = "file"


class FinishReason(StrEnum):
    STOP = "stop"
    LENGTH = "length"
    TOOL_CALLS = "tool_calls"
    CONTENT_FILTER = "content_filter"
    REFUSAL = "refusal"
    ERROR = "error"
    CANCELLED = "cancelled"


class ResponseFormatKind(StrEnum):
    """Structured output: free text, any JSON object, or JSON that matches a schema."""

    TEXT = "text"
    JSON_OBJECT = "json_object"
    JSON_SCHEMA = "json_schema"


class PromptCacheMode(StrEnum):
    """Prompt caching: off, left to the provider, or at marked breakpoints."""

    OFF = "off"
    AUTO = "auto"
    EXPLICIT = "explicit"


class Residency(StrEnum):
    """Where a provider may process a tenant's text (processing-region choice)."""

    ANY = "any"
    REGION = "region"  # only in the regions the tenant lists
    IN_COUNTRY = "in_country"
    ON_PREMISES = "on_premises"  # local-only mode: no outside model at all


class ProviderKind(StrEnum):
    """Where a provider runs. Local-only mode allows only the last two."""

    HOSTED = "hosted"
    SELF_HOSTED = "self_hosted"
    IN_PROCESS = "in_process"


class EmbeddingPurpose(StrEnum):
    QUERY = "query"
    DOCUMENT = "document"


class BatchState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BudgetPeriod(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class BudgetAction(StrEnum):
    """What happens when a budget is used up."""

    WARN = "warn"
    FALLBACK_CHEAPER = "fallback_cheaper"
    STOP = "stop"


class UsageGrouping(StrEnum):
    ROLE = "role"
    MODEL = "model"
    PROVIDER = "provider"
    WORKSPACE = "workspace"
    DAY = "day"


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class MediaRef:
    """A picture, sound or file in the object store (``kazsocial.modules.storage.ports``), by its key."""

    key: str
    mime_type: str


@dataclass(frozen=True, slots=True)
class ContentPart:
    """One part of a message: text, or a reference to media."""

    kind: PartKind
    text: str = ""
    media: MediaRef | None = None


@dataclass(frozen=True, slots=True)
class ToolCallRequest:
    """A model asking to call a tool."""

    id: str
    name: str
    arguments_json: str


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """One message of a conversation with a model.

    Outside text (posts, pages, files, tool output, memory read back) is put
    in a message only after the data fence (``kazsocial.kernel.fence``).
    """

    role: MessageRole
    parts: tuple[ContentPart, ...]
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: tuple[ToolCallRequest, ...] = ()
    #: Prompt caching: cache the prompt up to and including this message.
    cache_breakpoint: bool = False


@dataclass(frozen=True, slots=True)
class ToolSchema:
    """A tool as a model sees it."""

    name: str
    description: str
    parameters: Mapping[str, object]  # JSON Schema
    strict: bool = True


@dataclass(frozen=True, slots=True)
class ResponseFormat:
    kind: ResponseFormatKind = ResponseFormatKind.TEXT
    name: str = ""
    schema: Mapping[str, object] | None = None
    strict: bool = True


@dataclass(frozen=True, slots=True)
class ChatRequest:
    """A request for a chat completion.

    ``model`` empty means the gateway picks the model from ``role``'s route.
    """

    messages: tuple[ChatMessage, ...]
    model: str = ""
    role: ModelRole | None = None
    tools: tuple[ToolSchema, ...] = ()
    tool_choice: str = "auto"  # auto, none, required, or one tool's name
    response_format: ResponseFormat = field(default_factory=ResponseFormat)
    temperature: float | None = None
    top_p: float | None = None
    max_output_tokens: int | None = None
    reasoning: ReasoningLevel = ReasoningLevel.OFF
    stop: tuple[str, ...] = ()
    seed: int | None = None
    cache: PromptCacheMode = PromptCacheMode.AUTO
    timeout_s: float | None = None
    #: Labels the provider may keep: never personal data, never a secret.
    labels: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_tokens: int = 0
    reasoning_tokens: int = 0
    audio_seconds: float = 0.0
    images: int = 0


@dataclass(frozen=True, slots=True)
class ChatResponse:
    text: str
    finish_reason: FinishReason
    usage: TokenUsage
    model: str
    provider: str
    tool_calls: tuple[ToolCallRequest, ...] = ()
    #: The parsed object, when a JSON schema was asked for and the answer matched it.
    structured: Mapping[str, object] | None = None
    #: The provider's own request id, for support cases.
    request_id: str | None = None
    #: The provider's refusal text, kept apart from the answer.
    refusal: str | None = None


@dataclass(frozen=True, slots=True)
class ChatChunk:
    """One piece of a streamed answer."""

    text: str = ""
    tool_call: ToolCallRequest | None = None  # partial; joined by the caller
    finish_reason: FinishReason | None = None
    usage: TokenUsage | None = None  # on the last chunk


@dataclass(frozen=True, slots=True)
class EmbeddingRequest:
    texts: tuple[str, ...]
    model: str = ""
    purpose: EmbeddingPurpose = EmbeddingPurpose.DOCUMENT
    dimensions: int | None = None


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vectors: tuple[tuple[float, ...], ...]
    model: str
    dimensions: int
    usage: TokenUsage


@dataclass(frozen=True, slots=True)
class RerankRequest:
    query: str
    documents: tuple[str, ...]
    model: str = ""
    top_n: int | None = None


@dataclass(frozen=True, slots=True)
class RerankScore:
    index: int  # into the request's documents
    score: float


@dataclass(frozen=True, slots=True)
class TranscriptionRequest:
    audio: MediaRef
    model: str = ""
    language: str | None = None  # a BCP 47 hint, such as "ar" or "en"
    prompt: str = ""


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    start_s: float
    end_s: float
    text: str


@dataclass(frozen=True, slots=True)
class Transcription:
    text: str
    language: str | None
    duration_s: float
    segments: tuple[TranscriptSegment, ...] = ()


@dataclass(frozen=True, slots=True)
class Voice:
    id: str
    name: str
    language: str


@dataclass(frozen=True, slots=True)
class SpeechRequest:
    text: str
    voice: str
    model: str = ""
    language: str | None = None
    audio_format: str = "mp3"
    speed: float = 1.0


@dataclass(frozen=True, slots=True)
class SpeechAudio:
    audio: MediaRef
    duration_s: float


@dataclass(frozen=True, slots=True)
class ImageRequest:
    prompt: str
    model: str = ""
    size: str = "1024x1024"
    count: int = 1
    style: str = ""
    negative_prompt: str = ""
    #: For an edit: the picture to change, and the area to change.
    source: MediaRef | None = None
    mask: MediaRef | None = None


@dataclass(frozen=True, slots=True)
class GeneratedImage:
    image: MediaRef
    revised_prompt: str | None = None


@dataclass(frozen=True, slots=True)
class ModelPrice:
    """Prices in micro-units of *currency*: per million tokens, per audio minute, per image."""

    currency: str
    input_per_mtok: int
    output_per_mtok: int
    cached_input_per_mtok: int | None = None
    cache_write_per_mtok: int | None = None
    per_audio_minute: int | None = None
    per_image: int | None = None


@dataclass(frozen=True, slots=True)
class ModelInfo:
    id: str
    provider: str
    capabilities: frozenset[ModelCapability]
    context_window: int
    max_output_tokens: int
    price: ModelPrice | None = None
    regions: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    deprecated_on: datetime | None = None


@dataclass(frozen=True, slots=True)
class ProviderHealth:
    ok: bool
    latency_ms: int | None
    detail: str = ""  # a safe description, never an exception's text


@dataclass(frozen=True, slots=True)
class BatchJob:
    id: str
    state: BatchState
    total: int
    done: int
    failed: int
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """How a failed model call is tried again (a model call has no outward effect)."""

    max_attempts: int = 3
    base_delay_s: float = 0.5
    max_delay_s: float = 20.0
    retry_on_rate_limit: bool = True
    retry_on_server_error: bool = True
    retry_on_timeout: bool = True


@dataclass(frozen=True, slots=True)
class ModelProviderConfig:
    """One provider connection of a tenant (``model_providers``)."""

    __columns__: ClassVar[dict[str, object]] = {"secret_ref": "api_key_ref_id"}

    id: ModelProviderId
    option_id: str  # such as "model.provider.openai"
    name: str
    kind: ProviderKind
    base_url: str | None = None
    #: A reference into the vault, never the key itself.
    secret_ref: SecretRef | None = None
    region: str | None = None
    residency: Residency = Residency.ANY
    enabled: bool = True
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    requests_per_minute: int | None = None
    extra: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ModelTarget:
    provider_id: ModelProviderId
    model: str


@dataclass(frozen=True, slots=True)
class ModelRoute:
    """Which model plays *role* for a tenant, or for one workspace, and its fallbacks in order."""

    id: ModelRouteId
    role: ModelRole
    primary: ModelTarget
    fallbacks: tuple[ModelTarget, ...] = ()
    workspace_id: WorkspaceId | None = None
    reasoning: ReasoningLevel = ReasoningLevel.OFF
    temperature: float | None = None
    max_output_tokens: int | None = None
    #: Tell people when a fallback answered (``model.fallback_used``).
    notify_on_fallback: bool = True


@dataclass(frozen=True, slots=True)
class ModelUsageRecord:
    """One model call, for token accounting (``model_usage``)."""

    __columns__: ClassVar[dict[str, object]] = {"at": "occurred_at", "run_id": "agent_run_id",
                                                "usage": ("input_tokens", "output_tokens", "cached_tokens",
                                                          "reasoning_tokens")}

    provider_id: ModelProviderId
    model: str
    usage: TokenUsage
    cost_micros: int | None  # None: the price is not known
    currency: str
    at: datetime
    role: ModelRole | None = None
    run_id: UUID | None = None
    fallback_from: ModelTarget | None = None
    latency_ms: int | None = None


@dataclass(frozen=True, slots=True)
class UsageTotal:
    key: str  # a role, model, provider, workspace or day, per the grouping
    calls: int
    usage: TokenUsage
    cost_micros: int  # of the calls whose price is known
    currency: str
    unknown_calls: int = 0


@dataclass(frozen=True, slots=True)
class ModelBudget:
    """A spending limit for a tenant, a workspace or one role (``model_budgets``)."""

    __columns__: ClassVar[dict[str, object]] = {"action": "on_exhaust"}

    id: ModelBudgetId
    period: BudgetPeriod
    limit_micros: int
    currency: str
    action: BudgetAction
    warn_at_percent: int = 80
    workspace_id: WorkspaceId | None = None
    role: ModelRole | None = None


@dataclass(frozen=True, slots=True)
class BudgetStatus:
    budget: ModelBudget
    spent_micros: int
    reserved_micros: int
    period_start: datetime


# -- ports ------------------------------------------------------------------

class ModelProviderPort(Port):
    """What every provider answers: its models and its health."""

    @abstractmethod
    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        """The models this connection offers."""

    @abstractmethod
    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        """Capabilities, limits and prices of *model*."""

    @abstractmethod
    async def check_health(self, ctx: Context) -> ProviderHealth:
        """Whether the provider answers now, with its latency."""


class ChatModelPort(Port):
    """Chat completions, streaming and token counting."""

    @abstractmethod
    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        """One whole answer."""

    @abstractmethod
    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        """The answer piece by piece; the last chunk carries the usage."""

    @abstractmethod
    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        """How many input tokens *request* would use."""


class EmbeddingPort(Port):
    """Vectors for texts."""

    @abstractmethod
    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        """One vector per text, in order."""


class RerankPort(Port):
    """Ordering candidate texts by how well they answer a query."""

    @abstractmethod
    async def rerank(self, ctx: Context, request: RerankRequest) -> tuple[RerankScore, ...]:
        """Scores for the documents, best first."""


class SpeechToTextPort(Port):
    """Turning speech into text."""

    @abstractmethod
    async def transcribe(self, ctx: Context, request: TranscriptionRequest) -> Transcription:
        """The words spoken in the audio."""


class TextToSpeechPort(Port):
    """Turning text into speech."""

    @abstractmethod
    async def synthesise(self, ctx: Context, request: SpeechRequest) -> SpeechAudio:
        """The text spoken, stored in the object store."""

    @abstractmethod
    async def list_voices(self, ctx: Context, language: str | None) -> tuple[Voice, ...]:
        """The voices offered, for *language* or for every language."""


class ImageGenerationPort(Port):
    """Making and changing pictures."""

    @abstractmethod
    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        """New pictures from a prompt."""

    @abstractmethod
    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        """A changed copy of ``request.source``."""


class BatchPort(Port):
    """Many chat requests at a lower price, answered later (evaluations, backfills)."""

    @abstractmethod
    async def submit_batch(self, ctx: Context, requests: tuple[ChatRequest, ...]) -> BatchJob:
        """Queue *requests* as one batch."""

    @abstractmethod
    async def batch_status(self, ctx: Context, job_id: str) -> BatchJob:
        """Where the batch is."""

    @abstractmethod
    async def batch_results(self, ctx: Context, job_id: str) -> tuple[ChatResponse | None, ...]:
        """The answers in request order; None where a request failed."""

    @abstractmethod
    async def cancel_batch(self, ctx: Context, job_id: str) -> BatchJob:
        """Stop the batch."""


class ModelStorePort(Port):
    """A tenant's providers, routes, usage and budgets.

    Tables: ``model_providers``, ``model_routes``, ``model_usage``, ``model_budgets``.
    """

    @abstractmethod
    async def write_event(
        self, ctx: Context, event_type: str, aggregate_type: str, aggregate_id: str, payload: dict,
    ) -> None:
        """One event of the organisation, in the outbox."""

    @abstractmethod
    async def providers(self, ctx: Context) -> tuple[ModelProviderConfig, ...]:
        """Every provider connection of the tenant."""

    @abstractmethod
    async def save_provider(
        self, ctx: Context, provider: ModelProviderConfig, version: datetime | None = None
    ) -> ModelProviderId:
        """Add or change a provider connection."""

    @abstractmethod
    async def remove_provider(
        self, ctx: Context, provider_id: ModelProviderId, version: datetime | None = None, *,
        confirm: bool = False,
    ) -> tuple[str, ...]:
        """Remove a provider connection; routes that use it are refused first."""

    @abstractmethod
    async def routes(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ModelRoute, ...]:
        """The routes of the tenant, or those a workspace overrides."""

    @abstractmethod
    async def save_route(
        self, ctx: Context, route: ModelRoute, version: datetime | None = None
    ) -> ModelRouteId:
        """Add or change a route."""

    @abstractmethod
    async def remove_route(
        self, ctx: Context, route_id: ModelRouteId, version: datetime | None = None
    ) -> None:
        """Remove a route."""

    @abstractmethod
    async def record_usage(self, ctx: Context, record: ModelUsageRecord) -> None:
        """Write one call's usage and cost."""

    @abstractmethod
    async def usage_totals(
        self, ctx: Context, start: datetime, end: datetime, group_by: UsageGrouping
    ) -> tuple[UsageTotal, ...]:
        """Usage and cost between *start* and *end*, grouped."""

    @abstractmethod
    async def budgets(self, ctx: Context) -> tuple[ModelBudget, ...]:
        """Every budget of the tenant."""

    @abstractmethod
    async def save_budget(
        self, ctx: Context, budget: ModelBudget, version: datetime | None = None
    ) -> ModelBudgetId:
        """Add or change a budget."""

    @abstractmethod
    async def remove_budget(
        self, ctx: Context, budget_id: ModelBudgetId, version: datetime | None = None
    ) -> None:
        """Take a limit away."""

    @abstractmethod
    async def versions(self, ctx: Context) -> dict[UUID, datetime]:
        """``id -> updated_at`` of every provider, route and budget."""

    @abstractmethod
    async def budget_status(self, ctx: Context, budget_id: ModelBudgetId) -> BudgetStatus:
        """Spent and reserved so far in the current period."""

    @abstractmethod
    async def reserve_spend(
        self, ctx: Context, role: ModelRole | None, micros: int
    ) -> SpendReservationId:
        """Hold *micros* against every budget that applies, or raise ``QuotaExceeded``."""

    @abstractmethod
    async def settle_spend(self, ctx: Context, reservation_id: SpendReservationId, micros: int) -> None:
        """Replace a reservation with what the call really cost."""


#: Every enum of this port, with its titles in English and Arabic.


# -- language detection (moved from the agent: knowledge and the agent both use it) ------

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


@dataclass(frozen=True, slots=True)
class DetectedLanguage:
    code: str  # BCP 47, such as "ar" or "en"
    confidence: float
    script: str = ""  # ISO 15924, such as "Arab" or "Latn"
    dialect: ArabicDialect | None = None
    mixed: bool = False  # more than one language in the text


class LanguageDetectorPort(Port):
    """Which language a text is written in."""

    @abstractmethod
    async def detect_language(self, ctx: Context, text: str) -> DetectedLanguage:
        """The language of *text*, with the Arabic dialect when it reads one."""


ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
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
    ModelRole: {
        ModelRole.DRAFTING: B("Drafting posts", "صياغة المنشورات"),
        ModelRole.REPLYING: B("Replying", "كتابة الردود"),
        ModelRole.CLASSIFICATION: B("Classification", "التصنيف"),
        ModelRole.EMBEDDINGS: B("Embeddings", "التمثيلات المتجهية"),
        ModelRole.RERANKING: B("Reranking", "إعادة الترتيب"),
        ModelRole.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        ModelRole.TRANSLATION: B("Translation", "الترجمة"),
        ModelRole.VISION: B("Image understanding", "فهم الصور"),
        ModelRole.SPEECH_TO_TEXT: B("Speech to text", "تحويل الكلام إلى نص"),
        ModelRole.TEXT_TO_SPEECH: B("Text to speech", "تحويل النص إلى كلام"),
        ModelRole.IMAGE_GENERATION: B("Image generation", "توليد الصور"),
        ModelRole.SUMMARISATION: B("Summarisation", "التلخيص"),
        ModelRole.EXTRACTION: B("Fact extraction", "استخراج الحقائق"),
        ModelRole.REVIEWING: B("Draft review", "مراجعة المسودات"),
        ModelRole.JUDGING: B("Evaluation judge", "التحكيم في التقييمات"),
        ModelRole.AGENT: B("Planning and tool use", "التخطيط واستخدام الأدوات"),
        ModelRole.OCR: B("Reading text in images", "قراءة النص في الصور"),
    },
    ModelCapability: {
        ModelCapability.CHAT: B("Chat", "المحادثة"),
        ModelCapability.STREAMING: B("Streaming", "الإرسال المتدفق"),
        ModelCapability.TOOL_CALLING: B("Tool calling", "استدعاء الأدوات"),
        ModelCapability.STRUCTURED_OUTPUT: B("Structured output", "مخرجات منظَّمة"),
        ModelCapability.JSON_MODE: B("JSON mode", "وضع JSON"),
        ModelCapability.VISION_INPUT: B("Image input", "إدخال الصور"),
        ModelCapability.AUDIO_INPUT: B("Audio input", "إدخال الصوت"),
        ModelCapability.FILE_INPUT: B("Document input", "إدخال المستندات"),
        ModelCapability.EMBEDDINGS: B("Embeddings", "التمثيلات المتجهية"),
        ModelCapability.RERANKING: B("Reranking", "إعادة الترتيب"),
        ModelCapability.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        ModelCapability.SPEECH_TO_TEXT: B("Speech to text", "تحويل الكلام إلى نص"),
        ModelCapability.TEXT_TO_SPEECH: B("Text to speech", "تحويل النص إلى كلام"),
        ModelCapability.IMAGE_GENERATION: B("Image generation", "توليد الصور"),
        ModelCapability.PROMPT_CACHING: B("Prompt caching", "التخزين المؤقت للتعليمات"),
        ModelCapability.REASONING: B("Reasoning", "الاستدلال"),
        ModelCapability.BATCH: B("Batch processing", "المعالجة الدفعية"),
        ModelCapability.TOKEN_COUNTING: B("Token counting", "عدّ الرموز"),
    },
    ReasoningLevel: {
        ReasoningLevel.OFF: B("Off", "متوقف"),
        ReasoningLevel.LOW: B("Low", "منخفض"),
        ReasoningLevel.MEDIUM: B("Medium", "متوسط"),
        ReasoningLevel.HIGH: B("High", "مرتفع"),
        ReasoningLevel.MAXIMUM: B("Maximum", "أقصى"),
    },
    MessageRole: {
        MessageRole.SYSTEM: B("System", "النظام"),
        MessageRole.USER: B("User", "المستخدم"),
        MessageRole.ASSISTANT: B("Assistant", "المساعد"),
        MessageRole.TOOL: B("Tool", "الأداة"),
    },
    PartKind: {
        PartKind.TEXT: B("Text", "نص"),
        PartKind.IMAGE: B("Image", "صورة"),
        PartKind.AUDIO: B("Audio", "صوت"),
        PartKind.FILE: B("File", "ملف"),
    },
    FinishReason: {
        FinishReason.STOP: B("Finished", "اكتمل"),
        FinishReason.LENGTH: B("Length limit reached", "بلغ حد الطول"),
        FinishReason.TOOL_CALLS: B("Asked to call tools", "طلب استدعاء أدوات"),
        FinishReason.CONTENT_FILTER: B("Blocked by the provider's filter", "حجبه مرشّح المزوّد"),
        FinishReason.REFUSAL: B("The model refused", "رفض النموذج"),
        FinishReason.ERROR: B("Error", "خطأ"),
        FinishReason.CANCELLED: B("Cancelled", "أُلغي"),
    },
    ResponseFormatKind: {
        ResponseFormatKind.TEXT: B("Plain text", "نص عادي"),
        ResponseFormatKind.JSON_OBJECT: B("JSON object", "كائن JSON"),
        ResponseFormatKind.JSON_SCHEMA: B("JSON that matches a schema", "JSON مطابق لمخطط"),
    },
    PromptCacheMode: {
        PromptCacheMode.OFF: B("Off", "متوقف"),
        PromptCacheMode.AUTO: B("Automatic", "تلقائي"),
        PromptCacheMode.EXPLICIT: B("At marked points", "عند نقاط محددة"),
    },
    Residency: {
        Residency.ANY: B("Any region", "أي منطقة"),
        Residency.REGION: B("Chosen regions only", "المناطق المختارة فقط"),
        Residency.IN_COUNTRY: B("Inside the country", "داخل الدولة"),
        Residency.ON_PREMISES: B("Our own servers only", "خوادمنا الخاصة فقط"),
    },
    ProviderKind: {
        ProviderKind.HOSTED: B("Hosted service", "خدمة مستضافة"),
        ProviderKind.SELF_HOSTED: B("Self-hosted server", "خادم مستضاف ذاتيًا"),
        ProviderKind.IN_PROCESS: B("Inside KazSocial", "داخل KazSocial"),
    },
    EmbeddingPurpose: {
        EmbeddingPurpose.QUERY: B("Search query", "استعلام بحث"),
        EmbeddingPurpose.DOCUMENT: B("Stored text", "نص مخزَّن"),
    },
    BatchState: {
        BatchState.QUEUED: B("Queued", "في الانتظار"),
        BatchState.RUNNING: B("Running", "قيد التنفيذ"),
        BatchState.DONE: B("Done", "مكتمل"),
        BatchState.FAILED: B("Failed", "فشل"),
        BatchState.CANCELLED: B("Cancelled", "أُلغي"),
        BatchState.EXPIRED: B("Expired", "انتهت صلاحيته"),
    },
    BudgetPeriod: {
        BudgetPeriod.DAY: B("Daily", "يومي"),
        BudgetPeriod.WEEK: B("Weekly", "أسبوعي"),
        BudgetPeriod.MONTH: B("Monthly", "شهري"),
    },
    BudgetAction: {
        BudgetAction.WARN: B("Warn only", "تنبيه فقط"),
        BudgetAction.FALLBACK_CHEAPER: B("Switch to a cheaper model", "التحويل إلى نموذج أرخص"),
        BudgetAction.STOP: B("Stop model calls", "إيقاف طلبات النماذج"),
    },
    UsageGrouping: {
        UsageGrouping.ROLE: B("By role", "حسب الدور"),
        UsageGrouping.MODEL: B("By model", "حسب النموذج"),
        UsageGrouping.PROVIDER: B("By provider", "حسب المزوّد"),
        UsageGrouping.WORKSPACE: B("By workspace", "حسب مساحة العمل"),
        UsageGrouping.DAY: B("By day", "حسب اليوم"),
    },
}
