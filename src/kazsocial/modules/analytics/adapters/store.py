"""Analytics stores.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.analytics.ports import (
    AnalyticsStorePort,
    MetricQuery,
    MetricSeries,
    ReportId,
    ReportRecord,
    ReportSchedule,
    ReportScheduleId,
    Rollup,
    SavedView,
    SavedViewId,
)
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tenancy.ports import PageOf, PageRequest


class PostgresAnalyticsStore(Adapter, AnalyticsStorePort):
    """Analytics in Postgres. Stub: every method raises NotWired.

    analytics_rollups, reports, report_schedules and saved_views, through the platform's
    DatabasePort.
    """

    option_id = "analytics.store.postgres"

    async def write_rollups(self, ctx: Context, rollups: tuple[Rollup, ...]) -> int:
        self._not_wired()

    async def query_metrics(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        self._not_wired()

    async def save_report(self, ctx: Context, record: ReportRecord) -> ReportId:
        self._not_wired()

    async def reports(self, ctx: Context, page: PageRequest) -> PageOf[ReportRecord]:
        self._not_wired()

    async def save_report_schedule(self, ctx: Context, schedule: ReportSchedule) -> ReportScheduleId:
        self._not_wired()

    async def due_report_schedules(self, ctx: Context, now: datetime) -> tuple[ReportSchedule, ...]:
        self._not_wired()

    async def save_view(self, ctx: Context, view: SavedView) -> SavedViewId:
        self._not_wired()

    async def views(self, ctx: Context, owner: MemberId | None) -> tuple[SavedView, ...]:
        self._not_wired()


class ClickHouseAnalyticsStore(Adapter, AnalyticsStorePort):
    """Analytics in ClickHouse. Stub: every method raises NotWired.

    ClickHouse for large accounts' roll-ups; reports and schedules stay in Postgres.
    """

    option_id = "analytics.store.clickhouse"

    async def write_rollups(self, ctx: Context, rollups: tuple[Rollup, ...]) -> int:
        self._not_wired()

    async def query_metrics(self, ctx: Context, query: MetricQuery) -> tuple[MetricSeries, ...]:
        self._not_wired()

    async def save_report(self, ctx: Context, record: ReportRecord) -> ReportId:
        self._not_wired()

    async def reports(self, ctx: Context, page: PageRequest) -> PageOf[ReportRecord]:
        self._not_wired()

    async def save_report_schedule(self, ctx: Context, schedule: ReportSchedule) -> ReportScheduleId:
        self._not_wired()

    async def due_report_schedules(self, ctx: Context, now: datetime) -> tuple[ReportSchedule, ...]:
        self._not_wired()

    async def save_view(self, ctx: Context, view: SavedView) -> SavedViewId:
        self._not_wired()

    async def views(self, ctx: Context, owner: MemberId | None) -> tuple[SavedView, ...]:
        self._not_wired()
