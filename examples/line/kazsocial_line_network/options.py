"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "line.network"
_PKG = "kazsocial_line_network"
_CLASS = f"{_PKG}.adapters.network:LineNetwork"


def _py(option_id, en, ar, anchor, notes="", *, action="", status=Status.WIRED) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor,
                  notes=notes, action=action, status=status)


#: The methods with no LINE call yet. The class option is wired, so each says so.
_STUBS = (
    ("publish", "Publish", "النشر"),
    ("reply", "Reply in public", "الرد العلني"),
    ("conversation", "Read a conversation", "قراءة المحادثة"),
    ("delete", "Delete", "الحذف"),
    ("deletions", "List deletions", "سرد المحذوفات"),
    ("disconnect", "Disconnect", "فصل الحساب"),
    ("fetch_new", "Fetch new messages", "جلب الرسائل الجديدة"),
    ("start_connect", "Begin connecting", "بدء الربط"),
    ("finish_connect", "Finish connecting", "إتمام الربط"),
    ("lookup_person", "Look up a person", "البحث عن شخص"),
    ("reconcile", "Check an unsettled send", "فحص إرسال لم يُحسم"),
)

OPTIONS = (
    _py("line.network", "LINE", "لاين", _CLASS,
        "NetworkPort. A method with its own stub option below is not wired."),
    _py("line.webhook.verify", "Verify a webhook", "التحقق من الويب هوك",
        f"{_CLASS}.verify_webhook"),
    _py("line.webhook.receive", "Receive a webhook", "استقبال الويب هوك",
        f"{_CLASS}.receive"),
    _py("line.send", "Send a message", "إرسال رسالة", f"{_CLASS}.send_private",
        "Private. The reply token while it lives, otherwise a push.", action="line.send"),
    _py("line.account.token", "Save an account's token reference",
        "حفظ مرجع رمز الحساب", f"{_CLASS}.save_token_ref"),
    _py("line.message", "A message", "رسالة", f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("line.follow", "A follow or unblock", "متابعة أو إلغاء حظر",
        f"{_PKG}.kinds:EVENT_EFFECTS"),
    _py("line.unfollow", "A block", "حظر", f"{_PKG}.kinds:EVENT_EFFECTS"),
    _py("line.unsend", "An unsent message", "رسالة سُحب إرسالها",
        f"{_PKG}.kinds:EVENT_EFFECTS"),
    _py("line.floor.answer_only", "Only answer a person who wrote first",
        "لا يُرد إلا على من بادر بالكتابة", f"{_PKG}.kinds:FLOORS"),
    _py("line.floor.text_length", "A text message holds at most 5000 characters",
        "الرسالة النصية لا تتجاوز 5000 حرف", f"{_PKG}.kinds:FLOORS"),
    _py("line.floor.not_blocked", "Nothing is sent to a person who blocked the account",
        "لا يُرسل شيء إلى من حظر الحساب", f"{_PKG}.kinds:FLOORS"),
    _py("line.held.broadcast", "Broadcast, multicast and narrowcast stay off",
        "يبقى الإرسال الجماعي متوقفا", f"{_PKG}.kinds:HELD", status=Status.STUB),
    *(
        _py(f"line.stub.{name}", en, ar, f"{_CLASS}.{name}", status=Status.STUB)
        for name, en, ar in _STUBS
    ),
    Option("line.table.accounts", _AREA,
           B("Account token references", "مراجع رموز الحسابات"),
           "table:line_accounts"),
)
