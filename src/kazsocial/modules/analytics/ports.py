"""Analytics: how the accounts do, on every network.

Roll-ups are built from domain events and the network's shared metrics.
A metric that belongs to one platform is that platform's registered id.
People are pseudonymised. No export carries a network user id.
Evaluation lives in ``kazsocial.modules.evals``.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.base import Port
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.memory.ports import ExportFormat
from kazsocial.modules.models.ports import MediaRef, ProviderHealth
from kazsocial.modules.tenancy.ports import PageOf, PageRequest

ReportId = NewType("ReportId", UUID)
ReportScheduleId = NewType("ReportScheduleId", UUID)
SavedViewId = NewType("SavedViewId", UUID)


class Metric(StrEnum):
    """Shared metric ids. The same ids are in ``METRICS``. A platform adds its own."""

    IMPRESSIONS = "analytics.impressions"
    ENGAGEMENTS = "analytics.engagements"
    ENGAGEMENT_RATE = "analytics.engagement_rate"
    LIKES = "analytics.likes"
    REPLIES = "analytics.replies"
    REPOSTS = "analytics.reposts"
    QUOTES = "analytics.quotes"
    BOOKMARKS = "analytics.bookmarks"
    PROFILE_VISITS = "analytics.profile_visits"
    LINK_CLICKS = "analytics.link_clicks"
    VIDEO_VIEWS = "analytics.video_views"
    FOLLOWERS = "analytics.followers"
    FOLLOWER_GROWTH = "analytics.follower_growth"
    MENTIONS = "analytics.mentions"
    RESPONSE_TIME = "analytics.response_time"
    RESPONSE_RATE = "analytics.response_rate"
    APPROVAL_TIME = "analytics.approval_time"
    SENTIMENT_SCORE = "analytics.sentiment_score"
    SHARE_OF_VOICE = "analytics.share_of_voice"
    DRAFTS_CREATED = "analytics.drafts_created"
    DRAFTS_APPROVED = "analytics.drafts_approved"
    DRAFTS_EDITED = "analytics.drafts_edited"
    DRAFTS_REJECTED = "analytics.drafts_rejected"
    ESCALATIONS = "analytics.escalations"
    MODERATION_FLAGS = "analytics.moderation_flags"
    MODEL_COST = "analytics.model_cost"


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


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class MetricQuery:
    metrics: tuple[Metric, ...]
    start: datetime
    end: datetime
    granularity: Granularity = Granularity.DAY
    account_ids: tuple[ConnectedAccountId, ...] = ()
    campaign_id: UUID | None = None
    group_by: tuple[str, ...] = ()  # such as "account", "language", "topic"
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
    """``analytics_rollups``: one bucket of one metric."""

    __columns__: ClassVar[dict[str, str]] = {"dims": "dimensions"}

    metric: str
    granularity: Granularity
    bucket_start: datetime
    value: float
    dims: Mapping[str, str] = field(default_factory=dict)
    account_id: ConnectedAccountId | None = None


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
    """``reports``: a report definition."""

    id: ReportId
    name: str
    kind: ReportKind
    language: str
    shared: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ReportSchedule:
    """``report_schedules``: a report sent on a schedule."""

    id: ReportScheduleId
    report_id: ReportId
    cadence: Cadence
    format: ExportFormat
    recipients: tuple[MemberId, ...]
    active: bool = True


@dataclass(frozen=True, slots=True)
class SavedView:
    """``saved_views``: filters a member saved on a page."""

    __columns__: ClassVar[dict[str, str]] = {"owner": "member_id", "query": "filters"}

    id: SavedViewId
    name: str
    page: str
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
class DayCount:
    """One number of one workspace and day. No names and no words."""

    workspace_id: UUID | None
    day: date
    #: received, answered, waiting, answer_seconds, "refused.<step>", cost_micros, cost_unknown_calls.
    metric: str
    value: int
    currency: str = ""


class CountsPort(Port):
    """Numbers counted in the database, per workspace and day."""

    @abstractmethod
    async def counts(
        self, ctx: Context, start: datetime, end: datetime, time_zone: str
    ) -> tuple[DayCount, ...]:
        """What came in, was answered, waits, was refused and cost between *start* and *end*."""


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
}
