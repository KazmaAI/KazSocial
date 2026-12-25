"""Runs the periodic jobs the modules declare.

One worker at a time for each job and organisation: a claim in ``runtime_jobs``
that also keeps when the job is next due. Organisations take turns, a few at
once, and each runs its due jobs one after another. A job that fails or hangs is
reported by its type only, waits longer each time, and stops no other. Nothing
starts for an organisation that is not active.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from uuid import UUID

from kazsocial.kernel import callguard
from kazsocial.kernel.base import tenantless
from kazsocial.kernel.context import Actor, ActorKind, Context, bind_log
from kazsocial.kernel.errors import ConfigError, NotPermitted
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.kernel.registry import RegistryKind

logger = logging.getLogger(__name__)

_SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-0000000000ff")
#: How often the runner looks for due work.
_TICK_S = 15.0
_STEP_TIMEOUT_S = 60.0
#: A claim outlives the step's limit, so two workers never run one job together.
_LEASE_S = 180
_LONGEST_WAIT_S = 3600
#: Steps cancelled for time and still ending, held until they do.
_LEFT: set = set()


def _ended(task) -> None:
    _LEFT.discard(task)
    if not task.cancelled():
        task.exception()


class OwnSecrets:
    """The vault, for the secrets whose purpose starts with the module's own prefix."""

    def __init__(self, vault, prefixes: Sequence[str]) -> None:
        self._vault = vault
        self._prefixes = tuple(prefixes)

    def _mine(self, purpose: str) -> None:
        if not str(purpose).startswith(self._prefixes):
            raise NotPermitted("secrets.module")

    async def _checked(self, ctx, ref) -> None:
        self._mine((await self._vault.describe(ctx, ref)).purpose)

    async def put(self, ctx, name: str, value, *, purpose: str):
        self._mine(purpose)
        return await self._vault.put(ctx, name, value, purpose=purpose)

    async def resolve(self, ctx, ref):
        await self._checked(ctx, ref)
        return await self._vault.resolve(ctx, ref)

    async def delete(self, ctx, ref) -> None:
        await self._checked(ctx, ref)
        await self._vault.delete(ctx, ref)


def confined(job: Job, lend: Callable[[], Mapping[str, object]]) -> Job:
    """A stranger's job: its own parts and the database, and nothing leaves that can write."""

    async def step(ctx, run: JobRun) -> None:
        own = JobRun({"database": run.parts.get("database"), **lend()}, run.bookmark)
        with callguard.reading_only():
            try:
                await job.step(ctx, own)
            finally:
                run.bookmark = own.bookmark

    return replace(job, step=step)


def job_lender(registry, registries, http, secrets) -> Callable[[object], Mapping[str, object]]:
    """What composition gives ``discover``: each module's own adapters, HTTP and secrets."""

    def lend(module) -> Mapping[str, object]:
        adapters = {}
        for entry in registries.entries:
            if entry.kind is RegistryKind.NETWORKS and entry.module == module.id:
                try:
                    adapters[entry.id] = registry.network(entry.id)
                except ConfigError:
                    continue
        return {
            "adapters": adapters, "http": http,
            "secrets": OwnSecrets(secrets, module.manifest.prefixes),
        }

    return lend


def discover(
    modules: Sequence[object], lend: Callable[[object], Mapping[str, object]] | None = None,
) -> tuple[Job, ...]:
    """``JOBS`` of every module that has a ``jobs.py``. A broken one leaves only its own out.

    A module that is not built in gets ``confined`` jobs: the database, and what
    *lend* gives for it.
    """
    found: dict[str, Job] = {}
    for module in modules:
        name = f"{module.package}.jobs"
        try:
            jobs = tuple(importlib.import_module(name).JOBS)
        except ModuleNotFoundError as exc:
            if exc.name != name:
                logger.warning("A module's jobs are off: %s (%s).", module.id, type(exc).__name__)
            continue
        except Exception as exc:
            logger.warning("A module's jobs are off: %s (%s).", module.id, type(exc).__name__)
            continue
        for job in jobs:
            if job.name in found:
                raise ConfigError(f"Two jobs are named '{job.name}'. مهمتان باسم واحد.")
            if not getattr(module, "builtin", False):
                job = confined(job, partial(lend, module) if lend is not None else dict)
            found[job.name] = job
    return tuple(found.values())


class JobSchedule:
    """When each job is next due for each organisation, and who holds it."""

    def __init__(self, database) -> None:
        self._database = database

    async def claim(self, ctx: Context, job: Job) -> str | None:
        """The bookmark when the job is due and now held; None otherwise."""
        async def work(session):
            return await session.fetch_one(
                "insert into runtime_jobs (id, tenant_id, job, next_at, leased_until) "
                "values (%s, %s, %s, now(), now() + make_interval(secs => %s)) "
                "on conflict (tenant_id, job) do update set leased_until = excluded.leased_until "
                "where runtime_jobs.next_at <= now() and (runtime_jobs.leased_until is null "
                "or runtime_jobs.leased_until < now()) returning bookmark",
                (new_id(), ctx.tenant_id, job.name, _LEASE_S),
            )

        row = await self._database.transaction(ctx, work)
        return None if row is None else str(row["bookmark"])

    async def finish(self, ctx: Context, job: Job, bookmark: str, error: str) -> None:
        """Release the claim. Each failure in a row doubles the wait, to an hour at most."""
        async def work(session):
            await session.execute(
                "update runtime_jobs set leased_until = null, bookmark = %s, last_error = %s, "
                "failures = case when %s = '' then 0 else failures + 1 end, "
                "next_at = case when %s = '' "
                "then to_timestamp((floor(extract(epoch from now()) / %s) + 1) * %s) "
                "else now() + make_interval(secs => "
                "least(%s * power(2, least(failures, 10)), greatest(%s, %s))) end "
                "where tenant_id = %s and job = %s",
                (bookmark, error, error, error, job.every_s, job.every_s, job.every_s, job.every_s,
                 _LONGEST_WAIT_S, ctx.tenant_id, job.name),
            )

        await self._database.transaction(ctx, work)


class JobRunner:
    """The one loop that runs every declared job."""

    def __init__(
        self, jobs: Sequence[Job], parts: Mapping[str, object], *, tenants, active, schedule,
        open_for=None, tick_s: float = _TICK_S, step_timeout_s: float = _STEP_TIMEOUT_S,
        together: int = 2,
    ) -> None:
        self.jobs = tuple(jobs)
        self.parts = parts
        self._tenants = tenants
        self._active = active
        self._schedule = schedule
        #: ``(ctx, option_id) -> bool``: whether the organisation has the option on.
        self._open_for = open_for
        self._tick_s = tick_s
        self._step_timeout_s = step_timeout_s
        self._together = max(1, together)
        self._turn = 0
        self._task: asyncio.Task | None = None

    @tenantless
    async def run_once(self) -> None:
        """One turn of every organisation, starting one further on each time."""
        if self._tenants is None or not self.jobs:
            return
        named = sorted(str(item) for item in await self._tenants())
        if not named:
            return
        start = self._turn % len(named)
        self._turn += 1
        places = asyncio.Semaphore(self._together)

        async def one(tenant: str) -> None:
            async with places:
                await self._organisation(Context(
                    tenant_id=TenantId(UUID(tenant)),
                    actor=Actor(ActorKind.SYSTEM, _SYSTEM_ACTOR), trace_id="jobs",
                ))

        await asyncio.gather(*(one(tenant) for tenant in named[start:] + named[:start]))

    async def _organisation(self, ctx: Context) -> None:
        for job in self.jobs:
            try:
                await self._job(ctx, job)
            except Exception as exc:  # the schedule itself failed: the next job still runs
                logger.warning("A job was not run: %s (%s).", job.name, type(exc).__name__)

    async def _job(self, ctx: Context, job: Job) -> None:
        bind_log(ctx)
        # Asked before each job: an organisation may be suspended in the middle of a turn.
        if not await self._active(ctx):
            return
        if job.option_id and self._open_for is not None:
            if not await self._open_for(ctx, job.option_id):
                return
        bookmark = await self._schedule.claim(ctx, job)
        if bookmark is None:
            return
        run = JobRun(self.parts, bookmark)
        error = ""
        task = asyncio.ensure_future(job.step(ctx, run))
        # Not wait_for: a step that will not be cancelled holds nobody else up.
        done, _ = await asyncio.wait({task}, timeout=self._step_timeout_s)
        if not done:
            task.cancel()
            _LEFT.add(task)
            task.add_done_callback(_ended)
            error = "TimeoutError"
        elif task.cancelled():
            error = "CancelledError"
        elif task.exception() is not None:
            error = type(task.exception()).__name__
        if error:
            logger.warning("A periodic job failed: %s (%s).", job.name, error)
        await self._schedule.finish(ctx, job, run.bookmark, error)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        while True:
            try:
                await self.run_once()
            except Exception as exc:
                logger.warning("The periodic jobs could not be run: %s", type(exc).__name__)
            await asyncio.sleep(self._tick_s)

    async def stop(self) -> None:
        """Cancel the loop and wait for it. A held claim ends with its lease."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
