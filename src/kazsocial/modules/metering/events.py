"""The event types this module writes for plans, quotas and invoices."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("metering.quota_near_limit", B("Quota near its limit", "الحصة تقترب من حدها")),
    Declaration("metering.quota_exhausted", B("Quota exhausted", "نفدت الحصة")),
    Declaration("metering.plan_changed", B("Plan changed", "تغيّرت الباقة")),
    Declaration("metering.invoice_issued", B("Invoice issued", "صدرت فاتورة")),
)
