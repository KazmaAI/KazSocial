"""Reports: built on demand or on a schedule, exported as CSV, XLSX, JSON or PDF, in either language."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.analytics.ports import (
    AnalyticsStorePort,
    ExportedFile,
    ExportFormat,
    ExportTable,
    ExportWriterPort,
    MetricQuery,
    ReportRecord,
    ReportSchedule,
    ReportScheduleId,
    ReportSpec,
    SavedView,
    SavedViewId,
)
from kazsocial.modules.analytics.services.metrics import MetricsService
from kazsocial.modules.models.ports import ChatModelPort


class ReportService:
    """Builds, exports, schedules and sends reports."""

    def __init__(
        self,
        store: AnalyticsStorePort,
        writers: Mapping[ExportFormat, ExportWriterPort],
        metrics: MetricsService,
        models: ChatModelPort,
    ) -> None:
        self._store = store
        self._writers = writers
        self._metrics = metrics
        self._models = models

    async def build(self, ctx: Context, spec: ReportSpec) -> ReportRecord:
        """Build a report and keep it."""
        not_wired("analytics.reports")

    async def export(self, ctx: Context, table: ExportTable, format: ExportFormat) -> ExportedFile:
        """A table as a file; no export carries an X user id."""
        not_wired("analytics.export")

    async def schedule(self, ctx: Context, schedule: ReportSchedule) -> ReportScheduleId:
        """Send a report on a schedule to members, through their notification channels."""
        not_wired("analytics.reports.schedule")

    async def run_due(self, ctx: Context, now: datetime) -> int:
        """Build and send every report that is due; the count sent."""
        not_wired("analytics.reports.run_due")

    async def save_view(self, ctx: Context, view: SavedView) -> SavedViewId:
        """Keep a member's dashboard or query."""
        not_wired("analytics.saved_views")

    async def executive_summary(self, ctx: Context, query: MetricQuery, locale: Locale) -> str:
        """A short written summary of the period, in *locale*, every number from the metrics."""
        not_wired("analytics.executive_summary")
