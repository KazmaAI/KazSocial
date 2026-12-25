"""The runtime module's periodic jobs."""

from __future__ import annotations

from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.runtime.services.watch import watch


async def _watch(ctx, run: JobRun) -> None:
    if run.parts.get("database") is not None and run.parts.get("alerts") is not None:
        await watch(ctx, run.parts)


async def _deletions(ctx, run: JobRun) -> None:
    host = run.parts.get("host")
    if host is not None:
        run.bookmark = await host.ask_deletions(ctx, after=run.bookmark)


JOBS: tuple[Job, ...] = (
    Job("alerts.watch", 60, _watch),
    Job("runtime.deletions", 900, _deletions),
)
