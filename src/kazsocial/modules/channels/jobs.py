"""The channels module's periodic jobs."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.channels.notifications import DigestCadence


async def _deliver(ctx, run: JobRun) -> None:
    channels = run.parts.get("channels")
    if channels is not None:
        await channels.deliver_due(ctx, 20)


async def _digests(ctx, run: JobRun) -> None:
    """Each cadence; a daily or weekly one goes only in the member's digest hour."""
    notifications = run.parts.get("notifications")
    if notifications is not None:
        now = datetime.now(timezone.utc)
        for cadence in DigestCadence:
            await notifications.send_digests(ctx, cadence, now)


async def _escalate(ctx, run: JobRun) -> None:
    notifications = run.parts.get("notifications")
    if notifications is not None:
        await notifications.escalate_unread(ctx, datetime.now(timezone.utc))


JOBS: tuple[Job, ...] = (
    Job("channels.deliver_due", 30, _deliver),
    # Once an hour: a second run in the digest hour could send a second digest.
    Job("notify.digests", 3600, _digests),
    Job("notify.escalate", 300, _escalate),
)
