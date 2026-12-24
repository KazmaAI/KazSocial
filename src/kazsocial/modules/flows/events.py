"""The event types this module writes to the outbox."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("flows.created", B("Flow created", "أُنشئ تدفق")),
    Declaration("flows.updated", B("Flow updated", "حُدّث تدفق")),
    Declaration("flows.paused", B("Flow paused", "أُوقف تدفق")),
    Declaration("flows.run_started", B("Flow run started", "بدأ تشغيل تدفق")),
    Declaration("flows.run_finished", B("Flow run finished", "انتهى تشغيل تدفق")),
    Declaration("flows.run_refused", B("Flow run refused", "رُفض تشغيل تدفق")),
    Declaration("flows.run_unknown", B("Flow run outcome unknown", "نتيجة تشغيل التدفق غير معروفة"),
                "Never retried."),
)
