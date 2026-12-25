"""Options for WhatsApp.

``whatsapp.network`` stays a stub: some port methods have no documented call.
Each method that works has its own wired option.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "networks.whatsapp"


_CLASS = "kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork"


def _o(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "",
       status: Status = Status.STUB) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action,
                  status=status)


def _m(option_id: str, method: str, en: str, ar: str, notes: str = "") -> Option:
    return _o(option_id, en, ar, f"{_CLASS}.{method}", notes, status=Status.WIRED)


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _AREA, B(en, ar), "table:" + table,
                  notes=f"The {table} table (docs/06-architecture.md).")


OPTIONS = (
    _o("whatsapp.network", "WhatsApp", "واتساب",
       "kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork",
       "Official Cloud API. Stub: connect, history, publish, reply, delete, lookup "
       "and deletions have no documented call."),
    _m("whatsapp.webhook.verify", "verify_webhook",
       "Verify a webhook", "التحقق من الويب هوك"),
    _m("whatsapp.webhook.challenge", "accept_challenge",
       "Answer the subscription challenge", "الرد على تحدي الاشتراك"),
    _m("whatsapp.webhook.receive", "receive",
       "Receive messages and delivery failures", "استقبال الرسائل وإخفاقات التسليم"),
    _m("whatsapp.send_private", "send_private",
       "Send a private message or an approved template",
       "إرسال رسالة خاصة أو قالب معتمد"),
    _m("whatsapp.reconcile", "reconcile",
       "Check an unsettled send", "فحص إرسال لم يُحسم",
       "Always answers unknown: the platform has no call that reads a send."),
    _m("whatsapp.account.connect", "connect_with_keys",
       "Connect an account with its keys", "ربط حساب بمفاتيحه",
       "The number and token are checked with Meta. The app secret is not: no page read says how."),
    _m("whatsapp.account.renew", "renew_token",
       "Renew an account's token", "تجديد رمز الحساب"),
    _m("whatsapp.disconnect", "disconnect",
       "Disconnect an account", "فصل حساب",
       "Destroys the stored token. Revoking it at Meta is the operator's step."),
    _m("whatsapp.account.token", "save_account_details",
       "Save an account's token reference", "حفظ مرجع رمز الحساب"),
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
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.customer_window",
       "A free-form reply only inside the reply window",
       "رد حر فقط داخل نافذة الرد",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.template_approved",
       "Outside the window, only an approved template",
       "خارج النافذة، قالب معتمد فقط",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.no_general_assistant",
       "No general-purpose assistant",
       "لا مساعد عام",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.opt_out",
       "A stop request ends further sends",
       "طلب الإيقاف ينهي الإرسال",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.no_impersonation",
       "Do not impersonate another business",
       "لا انتحال لعمل آخر",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.human_escalation",
       "Automation has a way to reach a person",
       "للأتمتة طريق إلى شخص",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.data_for_messaging",
       "Use WhatsApp data only to message that person",
       "بيانات واتساب للمراسلة مع ذلك الشخص فقط",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.no_sensitive_identifiers",
       "Do not ask for a full card, account or identity number",
       "لا طلب لرقم بطاقة أو حساب أو هوية كامل",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.no_health",
       "No health information where the law forbids it",
       "لا معلومات صحية حيث يمنعها النظام",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.no_forward_chat",
       "Do not forward one customer's chat to another",
       "لا إعادة توجيه محادثة عميل إلى عميل آخر",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.prohibited_use",
       "No prohibited organisation, activity or good",
       "لا جهة أو نشاط أو سلعة محظورة",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
    _o("whatsapp.floor.government_use",
       "Political and security use is refused",
       "الاستخدام السياسي والأمني مرفوض",
       "kazsocial.modules.networks.whatsapp.kinds:FLOORS", status=Status.WIRED),
)
