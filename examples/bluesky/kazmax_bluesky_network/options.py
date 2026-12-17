"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_AREA = "bluesky.network"
_PKG = "kazmax_bluesky_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes)


def _floor(option_id: str, en: str, ar: str) -> Option:
    return _py(option_id, en, ar, f"{_PKG}.kinds:FLOORS")


_HELD = f"{_PKG}.kinds:HELD"

OPTIONS = (
    _py("bluesky.network", "Bluesky", "بلوسكاي",
        f"{_PKG}.adapters.network:BlueskyNetwork",
        "NetworkPort stub. Nothing is sent until a method is wired."),
    _py("bluesky.deletion", "Clear a deletion", "مسح حذف",
        f"{_PKG}.kinds:on_network_deletion",
        "The SQL trigger listens for kind and lifted_at."),
    _py("bluesky.mention", "A mention", "إشارة",
        f"{_PKG}.kinds:INTERACTION_KINDS",
        "A mention facet on a post. Public."),
    _py("bluesky.reply", "A reply", "رد",
        f"{_PKG}.kinds:INTERACTION_KINDS",
        "An incoming reply. Public. The outgoing send is bluesky.reply.send."),
    _py("bluesky.direct_message", "A direct message", "رسالة مباشرة",
        f"{_PKG}.kinds:INTERACTION_KINDS",
        "Private. The migration inserts the kind."),
    _py("bluesky.publish", "Publish", "نشر",
        f"{_PKG}.kinds:PUBLIC_ACTIONS",
        "A public action. NetworkPort.publish."),
    _py("bluesky.reply.send", "Send a reply", "إرسال رد",
        _HELD,
        "Held. A public action. NetworkPort.reply is not wired."),
    _py("bluesky.direct_message.send", "Send a direct message", "إرسال رسالة مباشرة",
        _HELD,
        "Held. Not a public action. NetworkPort.send_private is not wired."),
    _py("bluesky.like", "Like", "إعجاب",
        _HELD,
        "Held. A public action. Not wired."),
    _py("bluesky.follow", "Follow", "متابعة",
        _HELD,
        "Held. A public action. Not wired."),
    _floor("bluesky.floor.no_automated_notify", "No automated notification", "لا إشعار آلي"),
    _floor("bluesky.floor.no_account_generation", "No account generation", "لا توليد لحسابات"),
    _floor("bluesky.floor.no_spam", "No spam", "لا إزعاج"),
    _floor("bluesky.floor.report_illegal", "Report illegal content", "الإبلاغ عن محتوى غير قانوني"),
    _floor("bluesky.floor.block_forbidden", "Block forbidden content", "منع المحتوى المحظور"),
    _floor("bluesky.floor.block_abusive_user", "Block an abusive user", "حظر المستخدم المسيء"),
    _floor("bluesky.floor.delete_on_request", "Delete on request", "الحذف عند الطلب"),
    _floor("bluesky.floor.answer_reports", "Answer reports", "الرد على البلاغات"),
    _floor("bluesky.floor.public_contact", "Public contact", "اتصال علني"),
    _floor("bluesky.floor.protect_secrets", "Protect secrets", "حماية الأسرار"),
    _floor("bluesky.floor.no_private_redisplay", "Do not republish a private message", "لا إعادة نشر لرسالة خاصة"),
    _floor("bluesky.floor.consent_for_private_text", "Consent before private text is kept", "موافقة قبل حفظ النص الخاص"),
    _floor("bluesky.floor.no_doxxing", "Do not publish personal data", "لا نشر للبيانات الشخصية"),
    _floor("bluesky.floor.no_sensitive_trait", "Do not store a sensitive trait", "لا تخزين لصفة حساسة"),
    _floor("bluesky.floor.no_impersonation", "Do not impersonate", "لا انتحال للهوية"),
    _floor("bluesky.floor.no_fake_engagement", "Do not fake engagement", "لا تفاعل زائف"),
    _floor("bluesky.floor.disclose_commercial", "Disclose commercial content", "الإفصاح عن المحتوى التجاري"),
    _floor("bluesky.floor.no_harassment", "Do not harass", "لا مضايقة"),
    _floor("bluesky.floor.no_child_harm", "No child sexual content", "لا محتوى جنسي للأطفال"),
    _floor("bluesky.floor.label_adult", "No unlabeled sexual content", "لا محتوى جنسي بلا وسم"),
    _floor("bluesky.floor.no_minors", "Do not collect a child's data", "لا جمع لبيانات طفل"),
    _floor("bluesky.floor.no_rate_abuse", "Do not abuse rate limits", "لا إساءة لحدود المعدل"),
    _floor("bluesky.floor.no_infringement", "Do not infringe intellectual property", "لا انتهاك للملكية الفكرية"),
    _floor("bluesky.floor.honour_thread_gate", "Honour a thread gate", "احترام بوابة الرد"),
    _floor("bluesky.floor.honour_logged_out_label", "Honour the logged-out label", "احترام وسم الزائر"),
    _floor("bluesky.floor.government_addendum", "Government addendum", "ملحق الجهات الحكومية"),
    _floor("bluesky.floor.prohibited_content", "Prohibited content", "محتوى محظور"),
    Option("bluesky.table.notes", _AREA, B("Stored notes", "ملاحظات مخزنة"),
           "table:bluesky_notes"),
)
