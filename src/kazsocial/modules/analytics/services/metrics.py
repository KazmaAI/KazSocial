"""Metrics: how the accounts and the team do.

Roll-ups are built from the domain events and X's metrics, under the tenant.
People appear only as pseudonyms (``kazsocial.modules.privacy.ports.PseudonymiserPort``).
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.analytics.ports import (
    AnalyticsStorePort,
    CountsPort,
    DayCount,
    Metric,
    MetricPoint,
    MetricQuery,
    MetricSeries,
    PostingSlot,
    SentimentPort,
    ShareOfVoiceRow,
    TopicCluster,
    TopicModelPort,
)
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.privacy.ports import PseudonymiserPort


def _at(day) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


class MetricsService:
    """Answers the questions of the analytics pages and reports."""

    def __init__(
        self,
        store: AnalyticsStorePort,
        sentiment: SentimentPort,
        topics: TopicModelPort,
        pseudonyms: PseudonymiserPort,
        counts: CountsPort | None = None,
    ) -> None:
        self._store = store
        self._sentiment = sentiment
        self._topics = topics
        self._pseudonyms = pseudonyms
        self._counts = counts

    async def _numbers(self, ctx: Context, query: MetricQuery) -> tuple[DayCount, ...]:
        """The counts of the asked days, of the bound workspace when there is one."""
        if ctx.actor.kind is not ActorKind.SYSTEM:
            ctx.require("analytics.view")
        found = await self._counts.counts(ctx, query.start, query.end, query.time_zone)
        if ctx.workspace_id is None:
            return found
        return tuple(c for c in found if c.workspace_id == ctx.workspace_id)

    async def home_numbers(self, ctx: Context, query: MetricQuery) -> tuple[DayCount, ...]:
        """Received, answered, waiting, refused and why, answer time and cost, per workspace and day."""
        return await self._numbers(ctx, query)

    async def roll_up(self, ctx: Context, since: datetime) -> int:
        """Build the roll-ups from events and X metrics since *since*; the buckets written."""
        not_wired("analytics.rollups")

    async def post_performance(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Impressions, engagements and clicks per post."""
        not_wired("analytics.post_performance")

    async def engagement(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Engagement and engagement rate over time."""
        not_wired("analytics.engagement")

    async def follower_growth(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Followers and their growth."""
        not_wired("analytics.follower_growth")

    async def response_times(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Time from a received message to the published reply, and the response rate."""
        days: dict[tuple, dict[str, int]] = {}
        for c in await self._numbers(ctx, query):
            days.setdefault((c.day, c.workspace_id), {})[c.metric] = c.value
        times, rates = [], []
        for (day, workspace), found in sorted(days.items(), key=lambda item: (item[0][0], str(item[0][1]))):
            at, dims = _at(day), {"workspace": str(workspace)}
            if found.get("answered"):
                times.append(MetricPoint(at, found.get("answer_seconds", 0) / found["answered"], dims))
            if found.get("received"):
                rates.append(MetricPoint(at, found.get("answered", 0) / found["received"], dims))
        return (MetricSeries(Metric.RESPONSE_TIME, tuple(times)),
                MetricSeries(Metric.RESPONSE_RATE, tuple(rates)))

    async def approval_times(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Time from a draft to its approval, by role and by reviewer."""
        not_wired("analytics.approval_times")

    async def sentiment_trend(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Sentiment of mentions over time, in English and Arabic."""
        not_wired("analytics.sentiment_trends")

    async def topics(self, ctx: Context, query: MetricQuery, max_topics: int) -> tuple[TopicCluster, ...]:
        """What people talk to the account about."""
        not_wired("analytics.topics")

    async def share_of_voice(
        self, ctx: Context, query: MetricQuery, names: tuple[str, ...]
    ) -> tuple[ShareOfVoiceRow, ...]:
        """The account's share of mentions against the names watched."""
        not_wired("analytics.share_of_voice")

    async def campaign_results(self, ctx: Context, campaign_id: UUID) -> tuple[MetricSeries, ...]:
        """A campaign's posts and what they achieved."""
        not_wired("analytics.campaigns")

    async def best_time_to_post(
        self, ctx: Context, account_id: ConnectedAccountId
    ) -> tuple[PostingSlot, ...]:
        """The hours the account's audience engages most, within its quiet hours."""
        not_wired("analytics.best_time_to_post")

    async def model_spend(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Model cost per workspace, currency and day, with the calls of unknown price."""
        days: dict[tuple, dict[str, int]] = {}
        for c in await self._numbers(ctx, query):
            if c.metric.startswith("cost_"):
                days.setdefault((c.day, c.workspace_id, c.currency), {})[c.metric] = c.value
        points = tuple(
            MetricPoint(_at(day), found.get("cost_micros", 0), {
                "workspace": str(workspace), "currency": currency,
                "unknown_calls": str(found.get("cost_unknown_calls", 0)),
            })
            for (day, workspace, currency), found in sorted(days.items(), key=lambda item: str(item[0]))
        )
        return (MetricSeries(Metric.MODEL_COST, points),)

    async def moderation_stats(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        """Flags, blocks and escalations over time."""
        not_wired("analytics.moderation")
