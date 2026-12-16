"""Metrics: posts and accounts measured over time."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XFollowDirection, XFollowSnapshotRecord, XMediaId, XPollId,
    XPollInfo, XPostAnalytics, XPostMetricsRecord, XPostRef, XPublicationId, XUserMetricsRecord,
)


class XMetricsService:
    """Collects post and account metrics on a schedule, for analytics and reports."""

    def __init__(self, api: XApiPort, records: XContentRecordsPort) -> None:
        self._api = api
        self._records = records

    async def collect_posts(
        self, ctx: Context, account_id: XAccountId, publication_ids: Sequence[XPublicationId],
    ) -> int:
        """Read and keep metrics of some publications; the number kept."""
        not_wired("x.workflow.metrics.posts")

    async def collect_due(self, ctx: Context) -> int:
        """Collect at set ages of each post (an hour, a day, a week)."""
        not_wired("x.workflow.metrics.collect_due")

    async def collect_account(self, ctx: Context, account_id: XAccountId) -> XUserMetricsRecord:
        """Followers, following, posts and lists now."""
        not_wired("x.workflow.metrics.users")

    async def follower_snapshot(
        self, ctx: Context, account_id: XAccountId, direction: XFollowDirection = XFollowDirection.FOLLOWERS,
    ) -> XFollowSnapshotRecord:
        """Keep the follower list of now and its change."""
        not_wired("x.workflow.metrics.follower_snapshot")

    async def follower_changes(
        self, ctx: Context, account_id: XAccountId, since: datetime,
    ) -> XFollowSnapshotRecord:
        """The change since *since*."""
        not_wired("x.workflow.metrics.follower_changes")

    async def post_analytics(
        self, ctx: Context, account_id: XAccountId, posts: Sequence[XPostRef], start: datetime, end: datetime,
    ) -> tuple[XPostAnalytics, ...]:
        """X's analytics of the account's posts."""
        not_wired("x.workflow.metrics.analytics")

    async def media_analytics(
        self, ctx: Context, account_id: XAccountId, media: Sequence[XMediaId], start: datetime, end: datetime,
    ) -> tuple[Mapping[str, object], ...]:
        """X's analytics of the account's media."""
        not_wired("x.workflow.metrics.media")

    async def top_posts(
        self, ctx: Context, account_id: XAccountId, start: datetime, end: datetime, *, limit: int = 10,
    ) -> tuple[XPostMetricsRecord, ...]:
        """The posts that did best in a period."""
        not_wired("x.workflow.metrics.top_posts")

    async def poll_results(self, ctx: Context, poll_id: XPollId) -> XPollInfo:
        """Votes of a poll."""
        not_wired("x.workflow.metrics.poll_results")
