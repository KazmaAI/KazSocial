"""The event types this module writes when an outward action's outcome is unknown."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("effects.outcome_unknown", B("Action outcome unknown", "نتيجة إجراء خارجي غير معروفة")),
    Declaration("effects.reconciled", B("Unknown outcome settled", "حُسمت نتيجة إجراء غير معروفة")),
)
