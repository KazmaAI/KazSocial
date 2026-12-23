"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_AREA = "wacloud.network"
_PKG = "kazmax_whatsapp_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *,
        status: Status = Status.STUB) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, status=status)


OPTIONS = (
    _py("wacloud.network", "Whatsapp", "واتساب",
        f"{_PKG}.adapters.network:WhatsappNetwork",
        "Cloud API: signed webhook in, private reply out.", status=Status.WIRED),
    _py("wacloud.deletion", "Clear a deletion", "مسح حذف",
        f"{_PKG}.kinds:on_network_deletion"),
    _py("wacloud.message", "A message", "رسالة",
        f"{_PKG}.kinds:INTERACTION_KINDS", status=Status.WIRED),
    _py("wacloud.floor.reply_only", "Answer only who wrote", "الرد فقط على من كتب",
        f"{_PKG}.kinds:FLOORS", status=Status.WIRED),
    _py("wacloud.floor.service_window", "24 hour window", "نافذة 24 ساعة",
        f"{_PKG}.kinds:FLOORS", status=Status.WIRED),
    _py("wacloud.floor.opt_out", "Opt-out", "إيقاف الرسائل",
        f"{_PKG}.kinds:FLOORS", status=Status.WIRED),
    _py("wacloud.floor.human_path", "A path to a person", "طريق إلى إنسان",
        f"{_PKG}.kinds:FLOORS", status=Status.WIRED),
    _py("wacloud.held.templates", "Template messages", "رسائل القوالب",
        f"{_PKG}.kinds:HELD"),
    Option("wacloud.table.tokens", _AREA, B("Token references", "مراجع الرموز"),
           "table:wacloud_tokens"),
    Option("wacloud.table.deliveries", _AREA, B("Delivery statuses", "حالات التسليم"),
           "table:wacloud_deliveries"),
)
