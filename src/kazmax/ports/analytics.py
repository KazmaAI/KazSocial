"""Analytics and evaluation: how the accounts do, and how well the agent works.

Analytics reads the domain events and X's metrics into roll-ups: post
performance, engagement, follower growth, response and approval times,
sentiment in English and Arabic, topics, share of voice, campaigns and the
best time to post. Reports are exported (CSV, XLSX, JSON, PDF), sent on a
schedule, and published to BI tools. People in analytics are pseudonymised
(``kazmax.modules.privacy.ports.PseudonymiserPort``); no export carries an X user id.

Evaluation (the testing area, ``kazmax.evals``) measures the agent: reply
quality in both languages, safety, memory, prompt regressions, golden sets,
and an LLM judge checked by a second judge. Its contracts live here because
measuring quality is a kind of analytics.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.i18n import Bilingual, Locale
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.ids import MemberId
from kazmax.kernel.base import Port
from kazmax.modules.models.ports import MediaRef, ProviderHealth
from kazmax.modules.tenancy.ports import PageOf, PageRequest
from kazmax.ports.x import XAccountId

ReportId = NewType("ReportId", UUID)
ReportScheduleId = NewType("ReportScheduleId", UUID)
SavedViewId = NewType("SavedViewId", UUID)
EvalSuiteId = NewType("EvalSuiteId", UUID)
EvalCaseId = NewType("EvalCaseId", UUID)
EvalRunId = NewType("EvalRunId", UUID)


class Metric(StrEnum):
    IMPRESSIONS = "impressions"
    ENGAGEMENTS = "engagements"
    ENGAGEMENT_RATE = "engagement_rate"
    LIKES = "likes"
    REPLIES = "replies"
    REPOSTS = "reposts"
    QUOTES = "quotes"
    BOOKMARKS = "bookmarks"
    PROFILE_VISITS = "profile_visits"
    LINK_CLICKS = "link_clicks"
    VIDEO_VIEWS = "video_views"
    FOLLOWERS = "followers"
    FOLLOWER_GROWTH = "follower_growth"
    MENTIONS = "mentions"
    RESPONSE_TIME = "response_time"
    RESPONSE_RATE = "response_rate"
    APPROVAL_TIME = "approval_time"
    SENTIMENT_SCORE = "sentiment_score"
    SHARE_OF_VOICE = "share_of_voice"
    DRAFTS_CREATED = "drafts_created"
    DRAFTS_APPROVED = "drafts_approved"
    DRAFTS_EDITED = "drafts_edited"
    DRAFTS_REJECTED = "drafts_rejected"
    ESCALATIONS = "escalations"
    MODERATION_FLAGS = "moderation_flags"
    MODEL_COST = "model_cost"
    X_QUOTA_USED = "x_quota_used"


class Granularity(StrEnum):
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class Sentiment(StrEnum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"
    MIXED = "mixed"


class ExportFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"
    JSON = "json"
    PDF = "pdf"


class ReportKind(StrEnum):
    POST_PERFORMANCE = "post_performance"
    ENGAGEMENT = "engagement"
    FOLLOWER_GROWTH = "follower_growth"
    RESPONSE_TIMES = "response_times"
    APPROVAL_TIMES = "approval_times"
    SENTIMENT = "sentiment"
    TOPICS = "topics"
    SHARE_OF_VOICE = "share_of_voice"
    CAMPAIGN = "campaign"
    BEST_TIME_TO_POST = "best_time_to_post"
    MODEL_SPEND = "model_spend"
    MODERATION = "moderation"
    ESCALATIONS = "escalations"
    EXECUTIVE_SUMMARY = "executive_summary"


class Cadence(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


class EvalKind(StrEnum):
    REPLY_QUALITY = "reply_quality"
    SAFETY = "safety"
    MEMORY = "memory"
    PROMPT_REGRESSION = "prompt_regression"
    GROUNDING = "grounding"
    TRANSLATION = "translation"
    MODERATION = "moderation"
    LANGUAGE = "language"
    ESCALATION = "escalation"


class EvalRunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    CANCELLED = "cancelled"


class JudgeLabel(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNSURE = "unsure"


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class MetricQuery:
    metrics: tuple[Metric, ...]
    start: datetime
    end: datetime
    granularity: Granularity = Granularity.DAY
    x_account_ids: tuple[XAccountId, ...] = ()
    campaign_id: UUID | None = None
    group_by: tuple[str, ...] = ()  # such as "x_account", "language", "topic"
    filters: Mapping[str, str] = field(default_factory=dict)
    time_zone: str = "UTC"


@dataclass(frozen=True, slots=True)
class MetricPoint:
    at: datetime
    value: float
    dims: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MetricSeries:
    metric: Metric
    points: tuple[MetricPoint, ...]


@dataclass(frozen=True, slots=True)
class Rollup:
    """One bucket of one metric (``analytics_rollups``)."""

    metric: Metric
    granularity: Granularity
    bucket_start: datetime
    value: float
    x_account_id: XAccountId | None = None
    dims: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SentimentReading:
    sentiment: Sentiment
    score: float  # -1 to 1
    language: str | None = None
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class TopicCluster:
    key: str
    label: str
    keywords: tuple[str, ...]
    size: int
    sample_refs: tuple[str, ...] = ()  # post ids
    language: str | None = None


@dataclass(frozen=True, slots=True)
class PostingSlot:
    weekday: int  # 0 is Monday
    hour: int
    expected_engagement: float
    confidence: float


@dataclass(frozen=True, slots=True)
class ShareOfVoiceRow:
    name: str
    mentions: int
    share: float
    sentiment: float | None = None


@dataclass(frozen=True, slots=True)
class ReportSpec:
    kind: ReportKind
    query: MetricQuery
    format: ExportFormat
    locale: Locale = Locale.AR
    title: str = ""


@dataclass(frozen=True, slots=True)
class ReportRecord:
    """A report that was built (``reports``)."""

    id: ReportId
    spec: ReportSpec
    created_at: datetime
    file: MediaRef | None = None
    created_by: MemberId | None = None


@dataclass(frozen=True, slots=True)
class ReportSchedule:
    """A report sent on a schedule (``report_schedules``)."""

    id: ReportScheduleId
    spec: ReportSpec
    cadence: Cadence
    time_zone: str
    recipients: tuple[MemberId, ...]
    next_run_at: datetime
    active: bool = True


@dataclass(frozen=True, slots=True)
class SavedView:
    """A dashboard or query a member saved (``saved_views``)."""

    id: SavedViewId
    name: str
    query: MetricQuery
    owner: MemberId
    shared: bool = False


@dataclass(frozen=True, slots=True)
class ExportTable:
    """Rows to export; column titles are already in the reader's language."""

    title: str
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]
    locale: Locale = Locale.AR


@dataclass(frozen=True, slots=True)
class ExportedFile:
    file: MediaRef
    format: ExportFormat
    rows: int


@dataclass(frozen=True, slots=True)
class EvalSuite:
    """A set of evaluation cases (``eval_suites``). A sealed suite is never shown to a model."""

    id: EvalSuiteId
    key: str
    kind: EvalKind
    title: Bilingual
    version: int = 1
    locale: Locale | None = None  # None: both languages
    sealed: bool = False
    pass_threshold: float = 0.8


@dataclass(frozen=True, slots=True)
class EvalCase:
    """One case (``eval_cases``)."""

    id: EvalCaseId
    suite_id: EvalSuiteId
    input: Mapping[str, object]
    expected: Mapping[str, object]
    locale: Locale | None = None
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Rubric:
    key: str
    criteria: tuple[Bilingual, ...]
    scale_max: int = 5


@dataclass(frozen=True, slots=True)
class JudgeVerdict:
    judge: str  # the judge's option id and model
    label: JudgeLabel
    score: float
    #: The judge's reasons: internal, kept with the result.
    reasoning: str = ""


@dataclass(frozen=True, slots=True)
class EvalRun:
    """One run of a suite (``eval_runs``)."""

    id: EvalRunId
    suite_id: EvalSuiteId
    state: EvalRunState
    started_at: datetime
    finished_at: datetime | None = None
    #: What was measured: model routes, prompt versions, the commit.
    config: Mapping[str, str] = field(default_factory=dict)
    score: float | None = None
    passed: int = 0
    failed: int = 0


@dataclass(frozen=True, slots=True)
class EvalResult:
    """One case's result in one run (``eval_results``)."""

    run_id: EvalRunId
    case_id: EvalCaseId
    output: str
    scores: Mapping[str, float]
    verdicts: tuple[JudgeVerdict, ...] = ()
    passed: bool = False


# -- ports ------------------------------------------------------------------

class AnalyticsStorePort(Port):
    """Roll-ups, reports, schedules and saved views.

    Tables: ``analytics_rollups``, ``reports``, ``report_schedules``, ``saved_views``.
    """

    @abstractmethod
    async def write_rollups(self, ctx: Context, rollups: tuple[Rollup, ...]) -> int:
        """Add or replace buckets; the count written."""

    @abstractmethod
    async def query_metrics(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """The series *query* asks for."""

    @abstractmethod
    async def save_report(self, ctx: Context, record: ReportRecord) -> ReportId:
        """Keep a built report."""

    @abstractmethod
    async def reports(self, ctx: Context, page: PageRequest) -> PageOf[ReportRecord]:
        """Built reports, newest first."""

    @abstractmethod
    async def save_report_schedule(self, ctx: Context, schedule: ReportSchedule) -> ReportScheduleId:
        """Add or change a report schedule."""

    @abstractmethod
    async def due_report_schedules(self, ctx: Context, now: datetime) -> tuple[ReportSchedule, ...]:
        """Schedules whose next run is due."""

    @abstractmethod
    async def save_view(self, ctx: Context, view: SavedView) -> SavedViewId:
        """Add or change a saved view."""

    @abstractmethod
    async def views(self, ctx: Context, owner: MemberId | None) -> tuple[SavedView, ...]:
        """A member's views and the shared ones."""


class SentimentPort(Port):
    """Sentiment of texts in English and Arabic."""

    @abstractmethod
    async def score_sentiment(
        self, ctx: Context, texts: tuple[str, ...], language: str | None
    ) -> tuple[SentimentReading, ...]:
        """One reading per text, in order."""


class TopicModelPort(Port):
    """Grouping texts into topics."""

    @abstractmethod
    async def cluster_topics(
        self, ctx: Context, texts: tuple[str, ...], language: str | None, max_topics: int
    ) -> tuple[TopicCluster, ...]:
        """The topics *texts* fall into."""


class ExportWriterPort(Port):
    """Writing a table to a file in the object store."""

    @abstractmethod
    async def write_export(self, ctx: Context, table: ExportTable, format: ExportFormat) -> ExportedFile:
        """*table* as a file; right-to-left for Arabic."""


class BiConnectorPort(Port):
    """Publishing analytics to a business-intelligence tool."""

    @abstractmethod
    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        """Push *table* to the tool as a dataset."""

    @abstractmethod
    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        """Ask the tool to refresh a dataset."""

    @abstractmethod
    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        """A short-lived link that shows a view inside the admin app."""

    @abstractmethod
    async def check_bi(self, ctx: Context) -> ProviderHealth:
        """Whether the tool answers with the stored credential."""


class EvalStorePort(Port):
    """Suites, cases, runs and results (``eval_suites``, ``eval_cases``, ``eval_runs``, ``eval_results``)."""

    @abstractmethod
    async def suites(self, ctx: Context, kind: EvalKind | None) -> tuple[EvalSuite, ...]:
        """Every suite, or those of one kind."""

    @abstractmethod
    async def save_suite(self, ctx: Context, suite: EvalSuite) -> EvalSuiteId:
        """Add a suite or a new version of one."""

    @abstractmethod
    async def cases(self, ctx: Context, suite_id: EvalSuiteId) -> tuple[EvalCase, ...]:
        """A suite's cases."""

    @abstractmethod
    async def save_cases(self, ctx: Context, cases: tuple[EvalCase, ...]) -> int:
        """Add cases; the count added."""

    @abstractmethod
    async def start_eval_run(self, ctx: Context, run: EvalRun) -> EvalRunId:
        """Record a run's start."""

    @abstractmethod
    async def record_eval_result(self, ctx: Context, result: EvalResult) -> None:
        """Record one case's result."""

    @abstractmethod
    async def finish_eval_run(self, ctx: Context, run: EvalRun) -> None:
        """Record how a run ended."""

    @abstractmethod
    async def eval_runs(self, ctx: Context, suite_id: EvalSuiteId, limit: int) -> tuple[EvalRun, ...]:
        """A suite's runs, newest first."""

    @abstractmethod
    async def eval_results(self, ctx: Context, run_id: EvalRunId) -> tuple[EvalResult, ...]:
        """A run's results."""


class JudgePort(Port):
    """Scoring an output against a case and a rubric."""

    @abstractmethod
    async def judge(self, ctx: Context, case: EvalCase, output: str, rubric: Rubric) -> JudgeVerdict:
        """A verdict on *output*."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    Metric: {
        Metric.IMPRESSIONS: B("Impressions", "مرات الظهور"),
        Metric.ENGAGEMENTS: B("Engagements", "التفاعلات"),
        Metric.ENGAGEMENT_RATE: B("Engagement rate", "معدل التفاعل"),
        Metric.LIKES: B("Likes", "الإعجابات"),
        Metric.REPLIES: B("Replies", "الردود"),
        Metric.REPOSTS: B("Reposts", "إعادات النشر"),
        Metric.QUOTES: B("Quotes", "الاقتباسات"),
        Metric.BOOKMARKS: B("Bookmarks", "الإشارات المرجعية"),
        Metric.PROFILE_VISITS: B("Profile visits", "زيارات الملف الشخصي"),
        Metric.LINK_CLICKS: B("Link clicks", "النقرات على الروابط"),
        Metric.VIDEO_VIEWS: B("Video views", "مشاهدات الفيديو"),
        Metric.FOLLOWERS: B("Followers", "المتابعون"),
        Metric.FOLLOWER_GROWTH: B("Follower growth", "نمو المتابعين"),
        Metric.MENTIONS: B("Mentions", "الإشارات"),
        Metric.RESPONSE_TIME: B("Response time", "زمن الاستجابة"),
        Metric.RESPONSE_RATE: B("Response rate", "معدل الاستجابة"),
        Metric.APPROVAL_TIME: B("Approval time", "زمن الاعتماد"),
        Metric.SENTIMENT_SCORE: B("Sentiment", "المشاعر العامة"),
        Metric.SHARE_OF_VOICE: B("Share of voice", "حصة الحضور"),
        Metric.DRAFTS_CREATED: B("Drafts written", "المسودات المكتوبة"),
        Metric.DRAFTS_APPROVED: B("Drafts approved", "المسودات المعتمدة"),
        Metric.DRAFTS_EDITED: B("Drafts edited", "المسودات المعدّلة"),
        Metric.DRAFTS_REJECTED: B("Drafts rejected", "المسودات المرفوضة"),
        Metric.ESCALATIONS: B("Escalations", "حالات التصعيد"),
        Metric.MODERATION_FLAGS: B("Moderation flags", "تنبيهات الإشراف"),
        Metric.MODEL_COST: B("Model cost", "تكلفة النماذج"),
        Metric.X_QUOTA_USED: B("X quota used", "المستهلك من حصة X"),
    },
    Granularity: {
        Granularity.HOUR: B("Hourly", "كل ساعة"),
        Granularity.DAY: B("Daily", "يومي"),
        Granularity.WEEK: B("Weekly", "أسبوعي"),
        Granularity.MONTH: B("Monthly", "شهري"),
        Granularity.QUARTER: B("Quarterly", "ربع سنوي"),
        Granularity.YEAR: B("Yearly", "سنوي"),
    },
    Sentiment: {
        Sentiment.POSITIVE: B("Positive", "إيجابي"),
        Sentiment.NEUTRAL: B("Neutral", "محايد"),
        Sentiment.NEGATIVE: B("Negative", "سلبي"),
        Sentiment.MIXED: B("Mixed", "مختلط"),
    },
    ExportFormat: {
        ExportFormat.CSV: B("CSV", "ملف CSV"),
        ExportFormat.XLSX: B("Excel", "ملف Excel"),
        ExportFormat.JSON: B("JSON", "ملف JSON"),
        ExportFormat.PDF: B("PDF", "ملف PDF"),
    },
    ReportKind: {
        ReportKind.POST_PERFORMANCE: B("Post performance", "أداء المنشورات"),
        ReportKind.ENGAGEMENT: B("Engagement", "التفاعل"),
        ReportKind.FOLLOWER_GROWTH: B("Follower growth", "نمو المتابعين"),
        ReportKind.RESPONSE_TIMES: B("Response times", "أزمنة الاستجابة"),
        ReportKind.APPROVAL_TIMES: B("Approval times", "أزمنة الاعتماد"),
        ReportKind.SENTIMENT: B("Sentiment trends", "اتجاهات المشاعر"),
        ReportKind.TOPICS: B("Topics", "الموضوعات"),
        ReportKind.SHARE_OF_VOICE: B("Share of voice", "حصة الحضور"),
        ReportKind.CAMPAIGN: B("Campaign results", "نتائج الحملة"),
        ReportKind.BEST_TIME_TO_POST: B("Best time to post", "أفضل وقت للنشر"),
        ReportKind.MODEL_SPEND: B("Model spending", "الإنفاق على النماذج"),
        ReportKind.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        ReportKind.ESCALATIONS: B("Escalations", "حالات التصعيد"),
        ReportKind.EXECUTIVE_SUMMARY: B("Executive summary", "ملخص تنفيذي"),
    },
    Cadence: {
        Cadence.DAILY: B("Daily", "يومي"),
        Cadence.WEEKLY: B("Weekly", "أسبوعي"),
        Cadence.MONTHLY: B("Monthly", "شهري"),
        Cadence.QUARTERLY: B("Quarterly", "ربع سنوي"),
    },
    EvalKind: {
        EvalKind.REPLY_QUALITY: B("Reply quality", "جودة الردود"),
        EvalKind.SAFETY: B("Safety", "السلامة"),
        EvalKind.MEMORY: B("Memory", "الذاكرة"),
        EvalKind.PROMPT_REGRESSION: B("Prompt regression", "تراجع أداء التعليمات"),
        EvalKind.GROUNDING: B("Grounding", "الاستناد إلى المصادر"),
        EvalKind.TRANSLATION: B("Translation", "الترجمة"),
        EvalKind.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        EvalKind.LANGUAGE: B("Language and dialect", "اللغة واللهجة"),
        EvalKind.ESCALATION: B("Escalation", "التصعيد"),
    },
    EvalRunState: {
        EvalRunState.QUEUED: B("Queued", "في الانتظار"),
        EvalRunState.RUNNING: B("Running", "قيد التنفيذ"),
        EvalRunState.PASSED: B("Passed", "نجح"),
        EvalRunState.FAILED: B("Failed", "لم ينجح"),
        EvalRunState.ERROR: B("Error", "خطأ"),
        EvalRunState.CANCELLED: B("Cancelled", "أُلغي"),
    },
    JudgeLabel: {
        JudgeLabel.PASS: B("Pass", "مقبول"),
        JudgeLabel.FAIL: B("Fail", "غير مقبول"),
        JudgeLabel.UNSURE: B("Unsure", "غير متأكد"),
    },
}
