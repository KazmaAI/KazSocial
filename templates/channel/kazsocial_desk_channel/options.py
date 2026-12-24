"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_AREA = "desk.channel"
_PKG = "kazsocial_desk_channel"

OPTIONS = (
    Option("desk.channel", _AREA, B("Desk channel", "قناة مكان"),
           f"py:{_PKG}.adapters.channel:DeskChannel",
           notes="ChannelPort stub. Nothing is sent until a method is wired."),
    Option("desk.table.chats", _AREA, B("Staff chats", "محادثات الموظفين"),
           "table:desk_chats"),
)
