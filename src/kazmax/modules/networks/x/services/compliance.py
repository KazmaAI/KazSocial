"""Compliance with X: deletions on X are honoured in KazmaX, and reach memory."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.memory.ports import ForgetLedgerPort, MemoryLifecyclePort
from kazmax.modules.observability.ports import AlertPort
from kazmax.modules.privacy.ports import PrivacyStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XAppId, XComplianceJobId, XComplianceJobRecord, XCompliancePort, XComplianceResult,
    XContentRecordsPort, XIntegrationRecordsPort,
)


class XComplianceService:
    """Finds posts and users deleted, protected or suspended on X and removes KazmaX's copies.

    Memory follows through the one forget path, so nothing comes back from any copy.
    """

    def __init__(
        self, compliance: XCompliancePort, records: XContentRecordsPort, integration: XIntegrationRecordsPort,
        forget_ledger: ForgetLedgerPort, memory: MemoryLifecyclePort, privacy: PrivacyStorePort,
        outbox: OutboxPort, alerts: AlertPort,
    ) -> None:
        self._compliance = compliance
        self._records = records
        self._integration = integration
        self._forget_ledger = forget_ledger
        self._memory = memory
        self._privacy = privacy
        self._outbox = outbox
        self._alerts = alerts

    async def start_posts_job(self, ctx: Context, app_id: XAppId) -> XComplianceJobRecord:
        """Submit the kept post ids to a batch job."""
        not_wired("x.workflow.compliance.posts_job")

    async def start_users_job(self, ctx: Context, app_id: XAppId) -> XComplianceJobRecord:
        """Submit the kept user ids to a batch job."""
        not_wired("x.workflow.compliance.users_job")

    async def poll_jobs(self, ctx: Context) -> int:
        """Check running jobs; the number finished."""
        not_wired("x.workflow.compliance.poll")

    async def apply_job(self, ctx: Context, job_id: XComplianceJobId) -> int:
        """Apply a finished job's results; the number of changes."""
        not_wired("x.workflow.compliance.apply")

    async def apply_result(self, ctx: Context, result: XComplianceResult) -> int:
        """Apply one result or stream event."""
        not_wired("x.workflow.compliance.apply_event")

    async def run_streams(self, ctx: Context, account_id: XAccountId) -> None:
        """Keep the compliance streams connected, where the plan allows them."""
        not_wired("x.workflow.compliance.stream")

    async def forget(self, ctx: Context, result: XComplianceResult) -> None:
        """Erase from every X table, then forget in memory and write x_compliance.deletion_applied."""
        not_wired("x.workflow.compliance.forget")

    async def run_due(self, ctx: Context) -> int:
        """Start the jobs that are due."""
        not_wired("x.workflow.compliance.schedule")

    async def check_deletion_deadline(self, ctx: Context) -> int:
        """How many stored deletions are still unfinished after X's 24 hours."""
        not_wired("x.workflow.compliance.deadline")
