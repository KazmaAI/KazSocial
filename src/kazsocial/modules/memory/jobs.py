"""The memory module's periodic jobs."""

from __future__ import annotations

from kazsocial.kernel.jobs import Job, JobRun


async def _converge(ctx, run: JobRun) -> None:
    """A bounded part of the forget ledger, from where the last step stopped."""
    forget = run.parts.get("memory_forget")
    if forget is not None:
        run.bookmark = str(await forget.converge(ctx, after=int(run.bookmark or 0), limit=50))


JOBS: tuple[Job, ...] = (Job("memory.converge", 600, _converge),)
