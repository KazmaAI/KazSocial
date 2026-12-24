"""The event types this module writes for model budgets and fallbacks."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("model.budget_near_limit", B("Model budget near its limit", "ميزانية النموذج تقترب من حدها")),
    Declaration("model.fallback_used", B("Fallback model used", "استُخدم النموذج البديل")),
)
