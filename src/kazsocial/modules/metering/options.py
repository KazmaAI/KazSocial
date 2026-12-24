"""Options of the metering module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_M = "metering"

OPTIONS: tuple[Option, ...] = (
    # --- metering -------------------------------------------------------------------------------------------
    Option(
        "metering.billing.manual", _M, B("Manual invoicing", "الفوترة اليدوية"),
        "py:kazsocial.modules.metering.adapters.billing:ManualBilling",
    ),
    Option(
        "metering.billing.moyasar", _M, B("Moyasar", "بوابة الدفع ميسّر"),
        "py:kazsocial.modules.metering.adapters.billing:MoyasarBilling",
    ),
    Option(
        "metering.billing.myfatoorah", _M, B("MyFatoorah", "بوابة الدفع ماي فاتورة"),
        "py:kazsocial.modules.metering.adapters.billing:MyFatoorahBilling",
    ),
    Option(
        "metering.billing.paddle", _M, B("Paddle", "منصة الدفع Paddle"),
        "py:kazsocial.modules.metering.adapters.billing:PaddleBilling",
    ),
    Option(
        "metering.billing.stripe", _M, B("Stripe", "بوابة الدفع Stripe"),
        "py:kazsocial.modules.metering.adapters.billing:StripeBilling",
    ),
    Option(
        "metering.billing.sync", _M,
        B("Sync usage to the billing provider", "مزامنة الاستخدام مع مزوّد الفوترة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.sync_billing",
    ),
    Option(
        "metering.billing.tap", _M, B("Tap Payments", "بوابة الدفع Tap"),
        "py:kazsocial.modules.metering.adapters.billing:TapBilling",
    ),
    Option(
        "metering.billing.webhooks", _M,
        B("Billing provider webhooks", "خطافات ويب مزوّد الفوترة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.handle_billing_event",
    ),
    Option(
        "metering.e_invoicing", _M, B("Government e-invoicing", "الفوترة الإلكترونية الحكومية"),
        "py:kazsocial.modules.metering.services.service:MeteringService.submit_e_invoice",
        notes=(
            "Saudi ZATCA (FATOORA) clearance and reporting first; others by country. Verify the current rules"
            " before wiring."
        ),
    ),
    Option(
        "metering.export", _M, B("Usage export", "تصدير الاستخدام"),
        "py:kazsocial.modules.metering.services.service:MeteringService.export_usage",
    ),
    Option(
        "metering.invoices", _M, B("Invoices", "الفواتير"),
        "table:invoices",
    ),
    Option(
        "metering.invoices.issue", _M, B("Issue invoices", "إصدار الفواتير"),
        "py:kazsocial.modules.metering.services.service:MeteringService.issue_invoice",
    ),
    Option(
        "metering.period_close", _M, B("Close a billing period", "إقفال فترة الفوترة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.close_period",
    ),
    Option(
        "metering.plans", _M, B("Plans", "الباقات"),
        "table:plans",
        notes="The install's catalogue of plans lives under the platform tenant.",
    ),
    Option(
        "metering.plans.assign", _M, B("Assign a plan", "تعيين باقة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.assign_plan",
    ),
    Option(
        "metering.plans.change", _M, B("Change plan", "تغيير الباقة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.change_plan",
    ),
    Option(
        "metering.plans.presets", _M, B("Preset plans", "باقات جاهزة"),
        "py:kazsocial.modules.metering.services.plans:DEFAULT_PLANS",
    ),
    Option(
        "metering.quota.check", _M, B("Check a quota", "فحص الحصة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.check_quota",
    ),
    Option(
        "metering.quota.enforce", _M, B("Refuse over the hard limit", "رفض ما يتجاوز الحد الأقصى"),
        "py:kazsocial.modules.metering.services.service:MeteringService.enforce",
    ),
    Option(
        "metering.quota.near_limit", _M, B("Warn near a limit", "التنبيه عند الاقتراب من الحد"),
        "py:kazsocial.modules.metering.services.service:MeteringService.warn_near_limit",
    ),
    Option(
        "metering.quota.reserve", _M,
        B("Reserve before costly calls", "الحجز قبل الاستدعاءات المكلفة"),
        "py:kazsocial.modules.metering.services.service:MeteringService.reserve",
    ),
    Option(
        "metering.record", _M, B("Record usage", "تسجيل الاستخدام"),
        "py:kazsocial.modules.metering.services.service:MeteringService.record",
    ),
    Option(
        "metering.tenant_plans", _M, B("Organisation plans", "باقات الجهات"),
        "table:tenant_plans",
        notes="A copy of the plan's limits, so editing the catalogue moves no tenant.",
    ),
    Option(
        "metering.usage.api_calls", _M, B("Count API calls", "عدّ طلبات الواجهة البرمجية"),
        "py:kazsocial.modules.metering.services.service:MeteringService.record_api_call",
    ),
    Option(
        "metering.usage.counters", _M, B("Usage counters", "عدّادات الاستخدام"),
        "table:usage_counters",
    ),
    Option(
        "metering.usage.events", _M, B("Usage events", "أحداث الاستخدام"),
        "table:usage_events",
    ),
    Option(
        "metering.usage.model_tokens", _M, B("Count model tokens", "عدّ رموز النماذج"),
        "py:kazsocial.modules.metering.services.service:MeteringService.record_model_tokens",
    ),
    Option(
        "metering.usage.postgres", _M, B("Usage meter in Postgres", "عدّاد الاستخدام في بوستغريس"),
        "py:kazsocial.modules.metering.adapters.postgres:PostgresUsageMeter",
        requires=("storage.postgres",),
    ),
    Option(
        "metering.usage.posts", _M, B("Count posts", "عدّ المنشورات"),
        "py:kazsocial.modules.metering.services.service:MeteringService.record_post",
    ),
    Option(
        "metering.usage.storage", _M, B("Measure storage", "قياس التخزين"),
        "py:kazsocial.modules.metering.services.service:MeteringService.measure_storage",
    ),
)
