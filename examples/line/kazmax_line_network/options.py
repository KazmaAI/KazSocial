"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_AREA = "line.network"
_PKG = "kazmax_line_network"
_CLASS = f"{_PKG}.adapters.network:LineNetwork"


def _py(option_id, en, ar, anchor, notes="", *, action="", status=Status.STUB) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor,
                  notes=notes, action=action, status=status)


OPTIONS = (
    _py("line.network", "LINE", "لاين", _CLASS, "NetworkPort. Methods below are wired."),
    _py("line.webhook.verify", "Verify a webhook", "التحقق من الويب هوك",
        f"{_CLASS}.verify_webhook", status=Status.WIRED),
    _py("line.webhook.receive", "Receive a webhook", "استقبال الويب هوك",
        f"{_CLASS}.receive", status=Status.WIRED),
    _py("line.send", "Send a message", "إرسال رسالة", f"{_CLASS}.send_private",
        "Private. A reply token while it lives, otherwise a push.",
        action="line.send", status=Status.WIRED),
    _py("line.deletion", "Clear a deletion", "مسح حذف", f"{_PKG}.kinds:on_network_deletion",
        "The SQL trigger listens for kind and lifted_at."),
    _py("line.message", "A message", "رسالة", f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("line.follow", "A follow or unblock", "متابعة أو إلغاء حظر",
        f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("line.unfollow", "A block", "حظر", f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("line.floor.answer_only", "Only answer a person who wrote first",
        "لا يُرد إلا على من بادر بالكتابة", f"{_PKG}.kinds:FLOORS"),
    _py("line.floor.text_length", "A text message holds at most 5000 characters",
        "الرسالة النصية لا تتجاوز 5000 حرف", f"{_PKG}.kinds:FLOORS"),
    _py("line.held.broadcast", "Broadcast, multicast and narrowcast stay off",
        "يبقى الإرسال الجماعي متوقفا", f"{_PKG}.kinds:HELD"),
    Option("line.table.notes", _AREA, B("Stored notes", "ملاحظات مخزنة"), "table:line_notes"),
    Option("line.table.accounts", _AREA,
           B("Account token references", "مراجع رموز الحسابات"),
           "table:line_accounts"),
)
