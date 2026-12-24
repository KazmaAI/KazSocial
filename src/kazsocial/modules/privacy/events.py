"""The event types this module writes for consent, retention and requests."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("privacy.dsr_received", B("Data subject request received", "ورد طلب من صاحب بيانات")),
    Declaration("privacy.dsr_completed", B("Data subject request completed", "اكتمل طلب صاحب البيانات")),
    Declaration("privacy.dsr_rejected", B("Data subject request rejected", "رُفض طلب صاحب البيانات")),
    Declaration("privacy.legal_hold_placed", B("Legal hold placed", "فُرض حفظ قانوني")),
    Declaration("privacy.legal_hold_released", B("Legal hold released", "رُفع حفظ قانوني")),
    Declaration("privacy.retention_applied", B("Retention rule applied", "طُبّقت قاعدة احتفاظ")),
    Declaration("privacy.consent_recorded", B("Consent recorded", "سُجّلت موافقة")),
    Declaration("privacy.consent_withdrawn", B("Consent withdrawn", "سُحبت موافقة")),
    Declaration("privacy.breach_recorded", B("Data breach recorded", "سُجّل خرق للبيانات")),
    Declaration("privacy.organisation_erased", B("Organisation's data erased", "مُحيت بيانات جهة")),
)
