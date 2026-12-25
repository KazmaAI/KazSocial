"""The event types this module writes for approvals, the stop switch and escalation."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("approvals.requested", B("Approval requested", "طُلبت موافقة")),
    Declaration("approvals.decided", B("Approval decided", "صدر قرار في طلب موافقة")),
    Declaration("approvals.expired", B("Approval expired", "انتهت مهلة طلب موافقة")),
    Declaration("approvals.delegation_changed",
                B("A delegation changed", "تغيّر تفويض")),
    Declaration("governor.kill_switch_engaged", B("Stop-all switch engaged", "فُعّل مفتاح الإيقاف الشامل")),
    Declaration("governor.kill_switch_released",
                B("Stop-all switch released", "أُلغي تفعيل مفتاح الإيقاف الشامل")),
    Declaration("governor.escalation_raised", B("Escalation raised", "رُفع تصعيد")),
    Declaration("governor.crisis_changed", B("The crisis level changed", "تغيّر مستوى الأزمة")),
)
