"""X's batch compliance jobs and compliance streams."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.networks.x.ports import (
    XAccountId, XComplianceJobInfo, XComplianceJobRef, XComplianceJobStatus, XComplianceKind, XCompliancePort,
    XComplianceResult,
)


class BatchCompliance(Adapter, XCompliancePort):
    """X API v2 compliance. Stub: every method raises NotWired.

    /2/compliance/jobs (create, upload ids to the signed URL, poll, download the
    results) and the compliance streams for posts, users, likes and labels.
    """

    option_id = "x.api.compliance.batch"

    # -- XCompliancePort ---------------------------------------------------

    async def create_compliance_job(
        self, ctx: Context, account_id: XAccountId, kind: XComplianceKind, *, name: str = "",
        resumable: bool = False,
    ) -> XComplianceJobInfo:
        self._not_wired()

    async def upload_compliance_ids(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobInfo, ids: Sequence[str],
    ) -> None:
        self._not_wired()

    async def compliance_job(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobRef,
    ) -> XComplianceJobInfo:
        self._not_wired()

    async def compliance_jobs(
        self, ctx: Context, account_id: XAccountId, kind: XComplianceKind, *,
        status: XComplianceJobStatus | None = None,
    ) -> tuple[XComplianceJobInfo, ...]:
        self._not_wired()

    async def cancel_compliance_job(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobRef,
    ) -> None:
        self._not_wired()

    async def compliance_results(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobInfo,
    ) -> tuple[XComplianceResult, ...]:
        self._not_wired()

    async def connect_posts_compliance(
        self, ctx: Context, account_id: XAccountId, *, partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    async def connect_users_compliance(
        self, ctx: Context, account_id: XAccountId, *, partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    async def connect_likes_compliance(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    async def connect_labels(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()
