"""The audit module's job: each organisation's chain is verified every day."""

from __future__ import annotations

import logging

from kazsocial.kernel.jobs import Job, JobRun

logger = logging.getLogger(__name__)


async def _verify(ctx, run: JobRun) -> None:
    """A broken chain is told to the operator. Nothing is repaired or changed here."""
    audit = run.parts.get("audit")
    if audit is None:
        return
    report = await audit.verify_chain(ctx)
    if report.broken_at is not None:
        logger.error(
            "The audit record of organisation %s is broken at record %s. "
            "سجل التدقيق للجهة %s مكسور عند السجل %s.",
            ctx.tenant_id, report.broken_at, ctx.tenant_id, report.broken_at,
        )


JOBS: tuple[Job, ...] = (Job("audit.verify", 86400, _verify),)
