"""The privacy module's periodic jobs."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.privacy.ports import DataClass


async def _retain(ctx, run: JobRun) -> None:
    """One data class a step, the next one the next time."""
    retention = run.parts.get("privacy_retention")
    if retention is None:
        return
    classes = list(DataClass)
    at = int(run.bookmark or 0) % len(classes)
    await retention.sweep(ctx, now=datetime.now(timezone.utc), data_class=classes[at])
    run.bookmark = str((at + 1) % len(classes))


JOBS: tuple[Job, ...] = (Job("privacy.retention", 300, _retain),)
