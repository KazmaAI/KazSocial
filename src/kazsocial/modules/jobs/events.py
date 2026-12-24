"""The event types this module writes when a job cannot be finished."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("jobs.dead_lettered", B("Job moved to dead letters", "نُقلت مهمة إلى قائمة المهام المتعثرة")),
)
