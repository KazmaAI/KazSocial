"""The event types this module writes when a job cannot be finished."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

EVENTS = (
    Declaration("jobs.dead_lettered", B("Job moved to dead letters", "نُقلت مهمة إلى قائمة المهام المتعثرة")),
)
