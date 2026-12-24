"""Trends and news on X: read, kept, and watched for chosen subjects."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.channels.ports import NotificationStore
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XNewsRef, XNewsStory, XPage, XTrend, XTrendLocation,
    XTrendsSnapshotRecord, XWoeid,
)


class XTrendsService:
    """Reads trends and X news, keeps snapshots, and alerts when a watched subject appears."""

    def __init__(self, api: XApiPort, records: XContentRecordsPort, notifications: NotificationStore) -> None:
        self._api = api
        self._records = records
        self._notifications = notifications

    async def by_location(self, ctx: Context, account_id: XAccountId, woeid: XWoeid) -> tuple[XTrend, ...]:
        """Trends of a country or town."""
        not_wired("x.workflow.trends.by_location")

    async def personalized(self, ctx: Context, account_id: XAccountId) -> tuple[XTrend, ...]:
        """Trends X chooses for the account."""
        not_wired("x.workflow.trends.personalized")

    async def locations(self, ctx: Context, account_id: XAccountId) -> tuple[XTrendLocation, ...]:
        """Places X has trends for."""
        not_wired("x.workflow.trends.locations")

    async def snapshot(
        self, ctx: Context, account_id: XAccountId, woeid: XWoeid | None = None,
    ) -> XTrendsSnapshotRecord:
        """Keep the trends of now."""
        not_wired("x.workflow.trends.snapshot")

    async def watch(
        self, ctx: Context, workspace_id: WorkspaceId, topics: frozenset[str], woeids: frozenset[XWoeid],
    ) -> None:
        """Kept as monitors of kind trend."""
        not_wired("x.workflow.trends.watch")

    async def search_news(self, ctx: Context, account_id: XAccountId, query: str) -> XPage[XNewsStory]:
        """Search X news stories."""
        not_wired("x.workflow.news.search")

    async def news_story(self, ctx: Context, account_id: XAccountId, story: XNewsRef) -> XNewsStory:
        """One story."""
        not_wired("x.workflow.news.get")

    async def watch_news(self, ctx: Context, workspace_id: WorkspaceId, queries: frozenset[str]) -> None:
        """Kept as monitors of kind news."""
        not_wired("x.workflow.news.watch")
