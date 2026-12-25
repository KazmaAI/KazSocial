"""The conversations module's periodic jobs."""

from __future__ import annotations

from kazsocial.kernel.jobs import Job, JobRun


async def _inbox(ctx, run: JobRun) -> None:
    upkeep = run.parts.get("inbox_upkeep")
    if upkeep is not None:
        await upkeep.run_due(ctx)


JOBS: tuple[Job, ...] = (Job("conversations.inbox.return", 300, _inbox),)
