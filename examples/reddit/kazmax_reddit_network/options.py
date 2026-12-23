"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_AREA = "reddit.network"
_PKG = "kazmax_reddit_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *,
        action: str = "", status: Status = Status.WIRED) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action, status=status)


OPTIONS = (
    _py("reddit.network", "Reddit", "ريديت",
        f"{_PKG}.adapters.network:RedditNetwork",
        "Polls the inbox and replies to comments."),
    _py("reddit.mention", "A mention", "إشارة", f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("reddit.comment_reply", "An answer to our post or comment", "رد على منشورنا أو تعليقنا",
        f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("reddit.reply", "Reply", "رد", f"{_PKG}.kinds:ACTION_KINDS",
        "A public action. NetworkPort.reply.", action="reddit.reply"),
    _py("reddit.floor.engaged_first", "Answer only a person who engaged first",
        "لا نرد إلا على من بادر بالتفاعل", f"{_PKG}.kinds:FLOORS"),
    _py("reddit.floor.opted_out", "Never answer a person who opted out",
        "لا نرد على من طلب التوقف", f"{_PKG}.kinds:FLOORS"),
    _py("reddit.held.private_message", "Private messages stay off.", "الرسائل الخاصة متوقفة.",
        f"{_PKG}.kinds:HELD", status=Status.STUB),
    _py("reddit.held.publish", "Starting new posts stays off.", "إنشاء منشورات جديدة متوقف.",
        f"{_PKG}.kinds:HELD", status=Status.STUB),
    Option("reddit.table.accounts", _AREA, B("Token references", "مراجع الرموز"),
           "table:reddit_tokens", status=Status.WIRED),
    Option("reddit.table.watched", _AREA, B("Watched comment ids", "معرفات التعليقات المراقبة"),
           "table:reddit_watched", status=Status.WIRED),
    Option("reddit.table.opted_out", _AREA, B("Opted out people", "من طلبوا التوقف"),
           "table:reddit_opted_out", status=Status.WIRED),
    Option("reddit.table.sends", _AREA, B("Send records", "سجلات الإرسال"),
           "table:reddit_sends", status=Status.WIRED),
)
