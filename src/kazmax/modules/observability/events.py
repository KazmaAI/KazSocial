"""The event types this module writes when an alert fires or clears."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

EVENTS = (
    Declaration("observability.alert_fired", B("Alert fired", "أُطلق تنبيه")),
    Declaration("observability.alert_resolved", B("Alert resolved", "زال سبب التنبيه")),
)
