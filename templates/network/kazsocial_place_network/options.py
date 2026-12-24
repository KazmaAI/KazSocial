"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_AREA = "place.network"
_PKG = "kazsocial_place_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action)


OPTIONS = (
    _py("place.network", "Place", "مكان",
        f"{_PKG}.adapters.network:PlaceNetwork",
        "NetworkPort stub. Nothing is sent until a method is wired."),
    _py("place.deletion", "Clear a deletion", "مسح حذف",
        f"{_PKG}.kinds:on_network_deletion",
        "The SQL trigger listens for kind and lifted_at."),
    _py("place.mention", "A mention", "إشارة",
        f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("place.private_note", "A private note", "ملاحظة خاصة",
        f"{_PKG}.kinds:INTERACTION_KINDS",
        "Private. The migration inserts the kind."),
    _py("place.publish", "Publish", "نشر",
        f"{_PKG}.kinds:PUBLIC_ACTIONS",
        "A public action. NetworkPort.publish.", action="place.publish"),
    _py("place.reply", "Reply", "رد",
        f"{_PKG}.kinds:ACTION_KINDS",
        "A public action. NetworkPort.reply.", action="place.reply"),
    _py("place.floor.one_rule", "One rule", "قاعدة واحدة",
        f"{_PKG}.kinds:FLOORS"),
    _py("place.held.until_terms",
        "This action stays off until the network's terms are recorded.",
        "يبقى هذا الإجراء متوقفا حتى تُسجَّل شروط الشبكة.",
        f"{_PKG}.kinds:HELD"),
    Option("place.table.notes", _AREA, B("Stored notes", "ملاحظات مخزنة"),
           "table:place_notes"),
)
