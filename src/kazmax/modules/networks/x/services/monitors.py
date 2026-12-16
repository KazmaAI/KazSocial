"""Monitors: keywords, searches, accounts and competitors watched on X."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import WorkspaceId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.events.ports import OutboxPort
from kazmax.ports.notifications import NotificationStore
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XAppId, XContentRecordsPort, XCountGranularity, XCounts, XIntegrationRecordsPort,
    XMonitorId, XMonitorMatchRecord, XMonitorRecord, XMonitorSpec, XShareOfVoice, XStreamEvent, XStreamPort,
    XStreamRuleChange, XUserMetricsRecord,
)


class XMonitorService:
    """Watches X for what an organisation cares about, by search or by the filtered stream."""

    def __init__(
        self, api: XApiPort, streams: XStreamPort, records: XContentRecordsPort,
        integration: XIntegrationRecordsPort, notifications: NotificationStore, outbox: OutboxPort,
    ) -> None:
        self._api = api
        self._streams = streams
        self._records = records
        self._integration = integration
        self._notifications = notifications
        self._outbox = outbox

    async def create(self, ctx: Context, workspace_id: WorkspaceId, spec: XMonitorSpec) -> XMonitorRecord:
        """Create a monitor."""
        not_wired("x.workflow.monitor.create")

    async def update(self, ctx: Context, monitor_id: XMonitorId, spec: XMonitorSpec) -> XMonitorRecord:
        """Change a monitor."""
        not_wired("x.workflow.monitor.update")

    async def delete(self, ctx: Context, monitor_id: XMonitorId) -> None:
        """Remove a monitor and its stream rule."""
        not_wired("x.workflow.monitor.delete")

    async def set_active(self, ctx: Context, monitor_id: XMonitorId, active: bool) -> None:
        """Pause or resume."""
        not_wired("x.workflow.monitor.pause")

    async def monitors(self, ctx: Context, workspace_id: WorkspaceId) -> tuple[XMonitorRecord, ...]:
        """Monitors of a workspace."""
        not_wired("x.workflow.monitor.list")

    async def run(self, ctx: Context, monitor_id: XMonitorId) -> int:
        """Search since the monitor's cursor; the number of matches."""
        not_wired("x.workflow.monitor.run")

    async def run_due(self, ctx: Context) -> int:
        """Run the monitors whose interval has passed."""
        not_wired("x.workflow.monitor.run_due")

    async def sync_stream_rules(self, ctx: Context, app_id: XAppId) -> XStreamRuleChange:
        """Add and delete filtered-stream rules so they match the active monitors."""
        not_wired("x.workflow.monitor.stream_rules")

    async def on_stream_event(self, ctx: Context, event: XStreamEvent) -> int:
        """Record the matches a stream event carries."""
        not_wired("x.workflow.monitor.from_stream")

    async def matches(
        self, ctx: Context, monitor_id: XMonitorId, page: PageRequest,
    ) -> PageOf[XMonitorMatchRecord]:
        """Matches, newest first."""
        not_wired("x.workflow.monitor.matches")

    async def volume(
        self, ctx: Context, monitor_id: XMonitorId, start: datetime, end: datetime,
        granularity: XCountGranularity = XCountGranularity.HOUR,
    ) -> XCounts:
        """Post counts for the monitor's query."""
        not_wired("x.workflow.monitor.volume")

    async def share_of_voice(
        self, ctx: Context, monitor_ids: Sequence[XMonitorId], start: datetime, end: datetime,
    ) -> XShareOfVoice:
        """Volumes per monitor over one period, for comparison."""
        not_wired("x.workflow.monitor.share_of_voice")

    async def competitor_snapshot(self, ctx: Context, monitor_id: XMonitorId) -> XUserMetricsRecord:
        """A competitor account's numbers now."""
        not_wired("x.workflow.monitor.competitor")

    async def check_spike(self, ctx: Context, monitor_id: XMonitorId) -> bool:
        """Alert when the volume rises well above its usual level."""
        not_wired("x.workflow.monitor.spike_alert")

    async def validate_query(self, ctx: Context, account_id: XAccountId, query: str) -> XStreamRuleChange:
        """Ask X to check the query without adding it."""
        not_wired("x.workflow.monitor.validate_query")
