"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_AREA = "telegram.network"
_PKG = "kazmax_telegram_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "",
        status: Status = Status.WIRED) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, status=status, notes=notes)


OPTIONS = (
    _py("telegram.network", "Telegram", "تيليغرام",
        f"{_PKG}.adapters.network:TelegramNetwork",
        "Webhook intake, private text messages and private replies."),
    _py("telegram.message", "A private message", "رسالة خاصة",
        f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("telegram.floor.person_wrote_first",
        "Answer only a person who wrote first", "لا رد إلا على من كتب أولا",
        f"{_PKG}.kinds:FLOORS"),
    _py("telegram.floor.not_blocked",
        "Never write to a person who blocked the bot", "لا مراسلة لمن حجب البوت",
        f"{_PKG}.kinds:FLOORS"),
    _py("telegram.held.broadcast",
        "Messages nobody asked for stay off", "تبقى الرسائل غير المطلوبة متوقفة",
        f"{_PKG}.kinds:HELD", status=Status.STUB),
    Option("telegram.table.bots", _AREA, B("Bot token references", "مراجع رموز البوتات"),
           "table:telegram_bots", status=Status.WIRED),
)
