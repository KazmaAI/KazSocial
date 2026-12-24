"""The event types this module writes for the audit log."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("audit.exported", B("Audit log exported", "صُدّر سجل التدقيق")),
    Declaration("audit.chain_broken", B("Audit chain broken", "انكسرت سلسلة سجل التدقيق")),
)
