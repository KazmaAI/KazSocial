"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_AREA = "place.channel"
_PKG = "kazmax_place_channel"

OPTIONS = (
    Option("place.channel", _AREA, B("Place channel", "قناة مكان"),
           f"py:{_PKG}.adapters.channel:PlaceChannel",
           notes="ChannelPort stub. Nothing is sent until a method is wired."),
    Option("place.table.chats", _AREA, B("Staff chats", "محادثات الموظفين"),
           "table:place_chats"),
)
