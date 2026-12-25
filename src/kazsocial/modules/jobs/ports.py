"""Jobs: background work, leases for singleton work, and the supervisor.

Every job runs under its tenant: a claimed job carries its ``tenant_id`` and
the worker builds the job's :class:`~kazsocial.kernel.context.Context` from it.
Work with no tenant is never queued.

A job that fails is retried with backoff up to its limit, then moved to dead
letters. A job whose outward action has an unknown outcome is never retried
blindly (docs/03-lessons.md, lesson 3): :attr:`RetryPolicy.retry_unknown_outcome`
is off and stays off for posting.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import ClassVar, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual, CalendarSystem  # CalendarSystem: the kernel's one list
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.kernel.base import Port, tenantless

JobId = NewType("JobId", UUID)
DeadLetterId = NewType("DeadLetterId", UUID)


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    RETRYING = "retrying"
    DEAD = "dead"
    CANCELLED = "cancelled"


class Lane(StrEnum):
    """Priority lanes. Workers take from higher lanes first, without starving lower ones."""

    INTERACTIVE = "interactive"  # approvals, replies a person is waiting for
    DEFAULT = "default"
    BULK = "bulk"  # exports, compliance jobs, re-embedding
    MAINTENANCE = "maintenance"  # retention sweeps, rollups


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Exponential backoff with jitter."""

    max_attempts: int = 5
    base_delay_s: float = 2.0
    multiplier: float = 2.0
    max_delay_s: float = 900.0
    jitter: float = 0.2
    #: Off: a job that may have acted already is shown to a person, never re-run.
    retry_unknown_outcome: bool = False


@dataclass(frozen=True, slots=True)
class FairnessPolicy:
    """How workers share themselves between tenants."""

    #: At most this many jobs of one tenant run at once, per queue.
    max_running_per_tenant: int = 4
    #: Weighted round robin between tenants; a plan may raise its weight.
    default_weight: int = 1


#: How long one job may run. Not a request's time limit, which stays under the
#: stale mark of a delivery.
JOB_TIME_LIMIT_S = 300.0


@dataclass(frozen=True, slots=True)
class JobSpec:
    kind: str
    payload: Mapping[str, object] = field(default_factory=dict)
    queue: str = "default"
    lane: Lane = Lane.DEFAULT
    priority: int = 0
    run_after: datetime | None = None
    #: The same key enqueued twice in one tenant makes one job.
    idempotency_key: str | None = None
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    timeout_s: float = JOB_TIME_LIMIT_S
    workspace_id: WorkspaceId | None = None


@dataclass(frozen=True, slots=True)
class ClaimedJob:
    id: JobId
    tenant_id: TenantId
    kind: str
    payload: Mapping[str, object]
    attempt: int
    lease_until: datetime
    trace_id: str
    workspace_id: WorkspaceId | None = None


@dataclass(frozen=True, slots=True)
class JobInfo:
    """``jobs``: one job, as the queue keeps it."""

    id: JobId
    kind: str
    status: JobStatus
    attempts: int
    queue: str
    lane: Lane
    created_at: datetime
    run_after: datetime | None = None
    finished_at: datetime | None = None
    last_error_code: str | None = None


@dataclass(frozen=True, slots=True)
class DeadLetter:
    """``dead_letters``: a job that used up its attempts, kept for a person to requeue or discard."""

    id: DeadLetterId
    job_id: JobId
    kind: str
    error_code: str
    dead_at: datetime
    attempts: int


@dataclass(frozen=True, slots=True)
class QueueStats:
    queued: int
    running: int
    retrying: int
    dead: int
    oldest_queued_age_s: float | None = None


@dataclass(frozen=True, slots=True)
class Lease:
    """``leases``: a named lease.

    The fencing token grows on every acquisition, so a stale holder is refused.
    """

    name: str
    holder: str
    fencing_token: int
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class TaskInfo:
    id: str
    name: str
    started_at: datetime
    tenant_id: TenantId | None = None
    deadline_at: datetime | None = None


class JobQueuePort(Port):
    """A durable queue of tenant-bound jobs."""

    @abstractmethod
    async def enqueue(self, ctx: Context, spec: JobSpec) -> JobId:
        """Queue one job; with an idempotency key already queued, return that job."""

    @abstractmethod
    async def enqueue_many(self, ctx: Context, specs: Sequence[JobSpec]) -> list[JobId]:
        """Queue several jobs in one transaction."""

    @abstractmethod
    async def get(self, ctx: Context, job_id: JobId) -> JobInfo | None:
        """One job."""

    @abstractmethod
    async def list_jobs(
        self, ctx: Context, *, status: JobStatus | None = None, kind: str | None = None, limit: int = 100
    ) -> list[JobInfo]:
        """The tenant's jobs, newest first."""

    @abstractmethod
    async def cancel(self, ctx: Context, job_id: JobId) -> bool:
        """Cancel a queued job; a running one is asked to stop at its next heartbeat."""

    @tenantless
    @abstractmethod
    async def claim(
        self,
        worker_id: str,
        *,
        queues: Sequence[str] = ("default",),
        lanes: Sequence[Lane] = tuple(Lane),
        limit: int = 1,
        lease_s: float = 60.0,
        fairness: FairnessPolicy | None = None,
    ) -> list[ClaimedJob]:
        """Take due jobs across tenants, fairly (``FOR UPDATE SKIP LOCKED`` in Postgres)."""

    @abstractmethod
    async def heartbeat(self, ctx: Context, job_id: JobId, worker_id: str, *, extend_s: float = 60.0) -> bool:
        """Extend the lease; ``False`` means the job was cancelled or taken over, so stop."""

    @abstractmethod
    async def complete(
        self, ctx: Context, job_id: JobId, worker_id: str, *, result: Mapping[str, object] | None = None
    ) -> None:
        """Mark the job done."""

    @abstractmethod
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
        """Record a failed attempt: retry with backoff, or move to dead letters."""

    @abstractmethod
    async def release(self, ctx: Context, job_id: JobId, worker_id: str) -> None:
        """Give a job back without counting an attempt (graceful shutdown)."""

    @abstractmethod
    async def list_dead(self, ctx: Context, *, limit: int = 100) -> list[DeadLetter]:
        """The tenant's dead letters."""

    @abstractmethod
    async def requeue_dead(self, ctx: Context, dead_letter_id: DeadLetterId) -> JobId:
        """Queue a dead job again, after a person looked at it."""

    @abstractmethod
    async def purge_dead(self, ctx: Context, *, before: datetime) -> int:
        """Delete dead letters older than *before*."""

    @tenantless
    @abstractmethod
    async def reap_expired(self) -> int:
        """Requeue jobs whose lease ran out (their worker died); return how many."""

    @tenantless
    @abstractmethod
    async def stats(self) -> dict[str, QueueStats]:
        """Install-wide counts per queue, for metrics and alerts."""


class LeasePort(Port):
    """Leases: singleton work per tenant, and leader election for the install."""

    @abstractmethod
    async def acquire(self, ctx: Context, name: str, holder: str, *, ttl_s: float) -> Lease | None:
        """Take the tenant's lease *name*, or ``None`` when another holder has it."""

    @abstractmethod
    async def renew(self, ctx: Context, lease: Lease, *, ttl_s: float) -> Lease | None:
        """Extend a held lease; ``None`` when it was lost."""

    @abstractmethod
    async def release(self, ctx: Context, lease: Lease) -> None:
        """Give the lease up."""

    @abstractmethod
    async def current(self, ctx: Context, name: str) -> Lease | None:
        """Who holds *name* now."""

    @tenantless
    @abstractmethod
    async def acquire_leader(self, name: str, holder: str, *, ttl_s: float) -> Lease | None:
        """Become the install's leader for *name* (scheduler, dispatcher, reaper)."""

    @tenantless
    @abstractmethod
    async def renew_leader(self, lease: Lease, *, ttl_s: float) -> Lease | None:
        """Stay leader; ``None`` means leadership was lost, so stop leading at once."""

    @tenantless
    @abstractmethod
    async def release_leader(self, lease: Lease) -> None:
        """Step down."""


class SupervisorPort(Port):
    """Starts background work by name, bounds it, and reports when it fails."""

    @abstractmethod
    async def spawn(
        self, ctx: Context, name: str, work: Callable[[], Awaitable[None]], *, deadline_s: float | None = None
    ) -> str:
        """Run *work* for the tenant in the background; return its task id."""

    @tenantless
    @abstractmethod
    async def spawn_system(
        self, name: str, work: Callable[[], Awaitable[None]], *, restart: bool = True
    ) -> str:
        """Run an install-wide loop (dispatcher, scheduler tick), restarting it if it dies."""

    @tenantless
    @abstractmethod
    async def running(self) -> list[TaskInfo]:
        """Every task this process supervises."""

    @tenantless
    @abstractmethod
    async def cancel(self, task_id: str, *, wait_s: float = 10.0) -> bool:
        """Cancel a task and wait for it, bounded by *wait_s*."""

    @tenantless
    @abstractmethod
    async def shutdown(self, *, wait_s: float = 30.0) -> None:
        """Stop taking work, release claimed jobs, and cancel the rest within *wait_s*."""


# -- calendars, holidays and recurrence ---------------------------------------------
# Gregorian and Hijri calendars are equals; holidays come per country, the Gulf states first.
# CalendarSystem is the kernel's one list (kazsocial.kernel.i18n), re-exported here.

CalendarId = NewType("CalendarId", UUID)


class RecurrenceKind(StrEnum):
    ONCE = "once"
    CRON = "cron"
    RRULE = "rrule"  # RFC 5545


class DayKind(StrEnum):
    HOLIDAY = "holiday"
    WEEKEND = "weekend"
    WORKING_OVERRIDE = "working_override"  # a weekend day declared a working day
    OBSERVANCE = "observance"  # marked, but not a day off


@dataclass(frozen=True, slots=True)
class CalendarDate:
    """A date in a calendar system."""

    system: CalendarSystem
    year: int
    month: int
    day: int


@dataclass(frozen=True, slots=True)
class CalendarDay:
    """``calendar_days``: a holiday, weekend or observance of one calendar."""

    __columns__: ClassVar[dict[str, object]] = {
        "name": ("name_en", "name_ar"), "hijri": ("hijri_year", "hijri_month", "hijri_day")}

    day: date
    kind: DayKind
    name: Bilingual | None = None
    hijri: CalendarDate | None = None


@dataclass(frozen=True, slots=True)
class Recurrence:
    kind: RecurrenceKind
    #: A cron expression, an RRULE, or empty for ``ONCE``.
    expression: str
    #: An IANA time zone, such as ``Asia/Kuwait``.
    timezone: str
    starts_at: datetime
    ends_at: datetime | None = None
    count: int | None = None


class CalendarSystemPort(Port):
    """One calendar system: conversion, month lengths and formatting."""

    @abstractmethod
    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        """*day* in this calendar."""

    @abstractmethod
    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        """The Gregorian date of *value*."""

    @abstractmethod
    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        """Days in a month of this calendar."""

    @abstractmethod
    async def month_names(self, ctx: Context) -> list[Bilingual]:
        """The month names in English and Arabic."""

    @tenantless
    @abstractmethod
    async def supported_range(self) -> tuple[date, date]:
        """The Gregorian range this calendar converts reliably."""


class HolidaySourcePort(Port):
    """Where a country's holidays come from."""

    @abstractmethod
    async def days(self, ctx: Context, country: str, start: date, end: date) -> list[CalendarDay]:
        """Holidays and weekend overrides of *country* (ISO 3166-1 alpha-2) between two dates."""

    @abstractmethod
    async def refresh(self, ctx: Context, calendar_id: CalendarId) -> int:
        """Reload a calendar from its source into ``calendar_days``; return the days written."""

    @tenantless
    @abstractmethod
    async def countries(self) -> list[str]:
        """The countries this source covers."""


class RecurrencePort(Port):
    """Expands recurrence rules into times."""

    @abstractmethod
    async def validate(self, ctx: Context, recurrence: Recurrence) -> list[str]:
        """Problems with the rule; empty when it is valid."""

    @abstractmethod
    async def next_times(
        self, ctx: Context, recurrence: Recurrence, *, after: datetime, count: int = 10
    ) -> list[datetime]:
        """The next *count* times after *after*, in UTC, across daylight-saving changes."""

    @abstractmethod
    async def describe(self, ctx: Context, recurrence: Recurrence) -> Bilingual:
        """The rule in plain English and Arabic."""


class CalendarStorePort(Port):
    """The stored days of each calendar (``calendars``, ``calendar_days``)."""

    @abstractmethod
    async def calendar_days(
        self, ctx: Context, calendar_id: CalendarId, start: date, end: date
    ) -> list[CalendarDay]:
        """The stored days of a calendar."""

    @abstractmethod
    async def put_calendar_days(
        self, ctx: Context, calendar_id: CalendarId, days: Sequence[CalendarDay]
    ) -> int:
        """Store days of a calendar, replacing those on the same dates."""
