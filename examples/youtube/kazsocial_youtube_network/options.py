"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "youtube.network"
_PKG = "kazsocial_youtube_network"


def _py(option_id: str, en: str, ar: str, anchor: str, *, action: str = "",
        status: Status = Status.WIRED) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, action=action, status=status)


OPTIONS = (
    _py("youtube.network", "YouTube comments", "تعليقات يوتيوب",
        f"{_PKG}.adapters.network:YoutubeNetwork"),
    _py("youtube.deletion", "Clear a deletion", "مسح حذف",
        f"{_PKG}.kinds:on_network_deletion", status=Status.STUB),
    _py("youtube.reply", "Reply to a comment", "الرد على تعليق",
        f"{_PKG}.kinds:ACTION_KINDS", action="youtube.reply"),
    _py("youtube.floor.consent", "Express consent to automated comments",
        "موافقة صريحة على التعليق الآلي", f"{_PKG}.kinds:FLOORS"),
    _py("youtube.floor.engaged", "Reply only to a person who commented",
        "الرد على من علّق فقط", f"{_PKG}.kinds:FLOORS"),
    Option("youtube.table.tokens", _AREA, B("Sign-in references", "مراجع تسجيل الدخول"),
           "table:youtube_tokens", status=Status.WIRED),
    Option("youtube.table.comments", _AREA, B("Tracked comment ids", "معرفات التعليقات المتابعة"),
           "table:youtube_comments", status=Status.WIRED),
    Option("youtube.table.sends", _AREA, B("Sent replies", "الردود المرسلة"),
           "table:youtube_sends", status=Status.WIRED),
    Option("youtube.table.oauth", _AREA, B("Pending sign-ins", "تسجيلات الدخول المعلقة"),
           "table:youtube_oauth", status=Status.WIRED),
)
