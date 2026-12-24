"""Redis job queue and leases."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.jobs.ports import (
    ClaimedJob,
    DeadLetter,
    DeadLetterId,
    FairnessPolicy,
    JobId,
    JobInfo,
    JobQueuePort,
    JobSpec,
    JobStatus,
    Lane,
    Lease,
    LeasePort,
    QueueStats,
)


class RedisJobQueue(Adapter, JobQueuePort):
    """Redis job queue. Stub: every method raises NotWired.

    Redis Streams with consumer groups (XREADGROUP and XAUTOCLAIM), one stream per lane.
    """

    option_id = "jobs.redis"

    async def enqueue(self, ctx: Context, spec: JobSpec) -> JobId:
        self._not_wired()

    async def enqueue_many(self, ctx: Context, specs: Sequence[JobSpec]) -> list[JobId]:
        self._not_wired()

    async def get(self, ctx: Context, job_id: JobId) -> JobInfo | None:
        self._not_wired()

    async def list_jobs(
        self, ctx: Context, *, status: JobStatus | None = None, kind: str | None = None, limit: int = 100
    ) -> list[JobInfo]:
        self._not_wired()

    async def cancel(self, ctx: Context, job_id: JobId) -> bool:
        self._not_wired()

    async def claim(
        self,
        worker_id: str,
        *,
        queues: Sequence[str] = ('default',),
        lanes: Sequence[Lane] = tuple(Lane),
        limit: int = 1,
        lease_s: float = 60.0,
        fairness: FairnessPolicy | None = None,
    ) -> list[ClaimedJob]:
        self._not_wired()

    async def heartbeat(self, ctx: Context, job_id: JobId, worker_id: str, *, extend_s: float = 60.0) -> bool:
        self._not_wired()

    async def complete(
        self, ctx: Context, job_id: JobId, worker_id: str, *, result: Mapping[str, object] | None = None
    ) -> None:
        self._not_wired()

    async def fail(
        self,
        ctx: Context,
        job_id: JobId,
        worker_id: str,
        *,
        error_code: str,
        detail: str = "",
        retryable: bool = True,
    ) -> JobStatus:
        self._not_wired()

    async def release(self, ctx: Context, job_id: JobId, worker_id: str) -> None:
        self._not_wired()

    async def list_dead(self, ctx: Context, *, limit: int = 100) -> list[DeadLetter]:
        self._not_wired()

    async def requeue_dead(self, ctx: Context, dead_letter_id: DeadLetterId) -> JobId:
        self._not_wired()

    async def purge_dead(self, ctx: Context, *, before: datetime) -> int:
        self._not_wired()

    async def reap_expired(self) -> int:
        self._not_wired()

    async def stats(self) -> dict[str, QueueStats]:
        self._not_wired()


class RedisLeases(Adapter, LeasePort):
    """Leases on Redis. Stub: every method raises NotWired.

    SET NX PX with a fencing counter (INCR) on one Redis primary.
    """

    option_id = "jobs.leases.redis"

    async def acquire(self, ctx: Context, name: str, holder: str, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def renew(self, ctx: Context, lease: Lease, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def release(self, ctx: Context, lease: Lease) -> None:
        self._not_wired()

    async def current(self, ctx: Context, name: str) -> Lease | None:
        self._not_wired()

    async def acquire_leader(self, name: str, holder: str, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def renew_leader(self, lease: Lease, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def release_leader(self, lease: Lease) -> None:
        self._not_wired()
