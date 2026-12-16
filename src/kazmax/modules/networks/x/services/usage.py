"""Usage of the X API: what the plan allows, what is used, and alerts near the limit."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.observability.ports import AlertPort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XAppId, XCapabilityPort, XDeveloperAccount, XIntegrationRecordsPort, XPlanView,
    XQuotaPort, XQuotaStatus, XRateLimitPort, XRateLimitState, XUsage, XUsageCredits, XUsageSnapshotRecord,
)


class XUsageService:
    """Shows each organisation its X plan and quota use, and alerts before the limit."""

    def __init__(
        self, api: XApiPort, quota: XQuotaPort, capabilities: XCapabilityPort, rate_limits: XRateLimitPort,
        integration: XIntegrationRecordsPort, outbox: OutboxPort, alerts: AlertPort,
    ) -> None:
        self._api = api
        self._quota = quota
        self._capabilities = capabilities
        self._rate_limits = rate_limits
        self._integration = integration
        self._outbox = outbox
        self._alerts = alerts

    async def read_usage(self, ctx: Context, account_id: XAccountId) -> XUsage:
        """X's count of posts read this cycle."""
        not_wired("x.workflow.usage.read")

    async def read_credits(self, ctx: Context, account_id: XAccountId) -> XUsageCredits:
        """The credit balance."""
        not_wired("x.workflow.usage.credits")

    async def snapshot(self, ctx: Context, app_id: XAppId) -> XUsageSnapshotRecord:
        """Keep usage and credits of now."""
        not_wired("x.workflow.usage.snapshot")

    async def plan_view(self, ctx: Context, account_id: XAccountId) -> XPlanView:
        """Capabilities, quota and usage together."""
        not_wired("x.workflow.usage.plan_view")

    async def check_thresholds(self, ctx: Context, account_id: XAccountId) -> XQuotaStatus:
        """Write quota.near_limit or quota.exhausted when a threshold is crossed."""
        not_wired("x.workflow.usage.alerts")

    async def developer_account(self, ctx: Context, account_id: XAccountId) -> XDeveloperAccount:
        """The developer account."""
        not_wired("x.workflow.usage.developer_account")

    async def rate_limits(self, ctx: Context, account_id: XAccountId) -> tuple[XRateLimitState, ...]:
        """Every known limit of the account."""
        not_wired("x.workflow.usage.rate_limits")
