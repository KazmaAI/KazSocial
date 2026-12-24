"""Options for WhatsApp. Every one is a stub."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_AREA = "networks.whatsapp"


def _o(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action)


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _AREA, B(en, ar), "table:" + table,
                  notes=f"The {table} table (docs/06-architecture.md).")


OPTIONS = (
    _o("whatsapp.network", "WhatsApp", "واتساب",
       "kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork",
       "Official HTTP API. Unwired."),
    _o("whatsapp.deletion", "Clear a deletion on WhatsApp",
       "مسح حذف على واتساب",
       "kazsocial.modules.networks.whatsapp.kinds:on_network_deletion",
       "No content copy is stored here."),
    _table("whatsapp.table.account_details", "whatsapp_account_details",
           "WhatsApp account details", "تفاصيل حساب واتساب"),
    _o("whatsapp.approval.send_template",
       "Approval: Send an approved template",
       "اعتماد: إرسال قالب معتمد",
       "kazsocial.modules.networks.whatsapp.kinds:ACTION_KINDS",
       action="whatsapp.send_template"),
    _o("whatsapp.floor.opt_in",
       "No send without opt-in",
       "لا إرسال دون موافقة",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.customer_window",
       "A free-form reply only inside the reply window",
       "رد حر فقط داخل نافذة الرد",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.template_approved",
       "Outside the window, only an approved template",
       "خارج النافذة، قالب معتمد فقط",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.no_general_assistant",
       "No general-purpose assistant",
       "لا مساعد عام",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.opt_out",
       "A stop request ends further sends",
       "طلب الإيقاف ينهي الإرسال",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.no_impersonation",
       "Do not impersonate another business",
       "لا انتحال لعمل آخر",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.human_escalation",
       "Automation has a way to reach a person",
       "للأتمتة طريق إلى شخص",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.data_for_messaging",
       "Use WhatsApp data only to message that person",
       "بيانات واتساب للمراسلة مع ذلك الشخص فقط",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.no_sensitive_identifiers",
       "Do not ask for a full card, account or identity number",
       "لا طلب لرقم بطاقة أو حساب أو هوية كامل",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.no_health",
       "No health information where the law forbids it",
       "لا معلومات صحية حيث يمنعها النظام",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.no_forward_chat",
       "Do not forward one customer's chat to another",
       "لا إعادة توجيه محادثة عميل إلى عميل آخر",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.prohibited_use",
       "No prohibited organisation, activity or good",
       "لا جهة أو نشاط أو سلعة محظورة",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
    _o("whatsapp.floor.government_use",
       "Political and security use is refused",
       "الاستخدام السياسي والأمني مرفوض",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS"),
)
