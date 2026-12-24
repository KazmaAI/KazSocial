"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "igdm.network"
_PKG = "kazsocial_instagram_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "",
        status: Status = Status.WIRED) -> Option:
    return Option(
        option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action, status=status)


OPTIONS = (
    _py("igdm.network", "Instagram", "إنستغرام",
        f"{_PKG}.adapters.network:InstagramNetwork", "Webhook intake, replies and private messages."),
    _py("igdm.comment", "A comment", "تعليق", f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("igdm.message", "A direct message", "رسالة مباشرة", f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("igdm.reply", "Reply to a comment", "الرد على تعليق",
        f"{_PKG}.kinds:ACTION_KINDS", action="igdm.reply"),
    _py("igdm.private_reply", "Private reply to a comment", "رد خاص على تعليق",
        f"{_PKG}.kinds:ACTION_KINDS", action="igdm.private_reply"),
    _py("igdm.floor.engaged_first", "Answer only a person who wrote first",
        "لا يُجاب إلا من كتب أولا",
        f"{_PKG}.kinds:FLOORS"),
    _py("igdm.floor.reply_window", "Meta's reply windows", "نوافذ الرد لدى ميتا",
        f"{_PKG}.kinds:FLOORS"),
    _py("igdm.floor.disclosure", "A private message says it is automated",
        "الرسالة الخاصة تصرح بأنها آلية", f"{_PKG}.kinds:FLOORS"),
    _py("igdm.floor.not_blocked", "Do not write to a person who blocked us", "لا يُكتب لمن حظرنا",
        f"{_PKG}.kinds:FLOORS"),
    _py("igdm.held.human_agent", "Human agent messages after 24 hours stay off",
        "رسائل الموظف بعد 24 ساعة متوقفة", f"{_PKG}.kinds:HELD", status=Status.STUB),
    Option("igdm.table.tokens", _AREA, B("Token references", "مراجع الرموز"), "table:igdm_tokens",
           status=Status.WIRED),
)
