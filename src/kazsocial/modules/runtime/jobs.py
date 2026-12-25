"""The runtime module's periodic jobs."""

from __future__ import annotations

from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.runtime.services.watch import watch


async def _watch(ctx, run: JobRun) -> None:
    if run.parts.get("database") is not None and run.parts.get("alerts") is not None:
        await watch(ctx, run.parts)


JOBS: tuple[Job, ...] = (Job("alerts.watch", 60, _watch),)
