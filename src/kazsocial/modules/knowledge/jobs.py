"""The knowledge module's periodic jobs."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.jobs import Job, JobRun


async def _expire(ctx, run: JobRun) -> None:
    lifecycle = run.parts.get("knowledge_lifecycle")
    if lifecycle is not None:
        await lifecycle.expire_due(ctx, datetime.now(timezone.utc))


async def _remove_files(ctx, run: JobRun) -> None:
    """The files of deleted documents; nothing without a file store."""
    lifecycle = run.parts.get("knowledge_files")
    if lifecycle is not None:
        await lifecycle.remove_deleted_files(ctx)


JOBS: tuple[Job, ...] = (
    Job("knowledge.expire", 3600, _expire),
    Job("knowledge.files.remove", 300, _remove_files),
)
