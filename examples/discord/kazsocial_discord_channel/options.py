"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_AREA = "discord.channel"
_PKG = "kazsocial_discord_channel"

OPTIONS = (
    Option("discord.channel", _AREA, B("Discord channel", "قناة ديسكورد"),
           f"py:{_PKG}.adapters.channel:DiscordChannel",
           notes="ChannelPort stub. Nothing is sent until a method is wired."),
    Option("discord.table.link_codes", _AREA, B("Link codes", "رموز الربط"),
           "table:discord_link_codes",
           notes="One-time codes for staff linking. A code works once."),
    Option("discord.table.links", _AREA, B("Linked staff", "الموظفون المرتبطون"),
           "table:discord_links",
           notes="One row per linked staff member."),
    Option("discord.table.cards", _AREA, B("Approval cards", "بطاقات الموافقة"),
           "table:discord_cards",
           notes="Each card is bound to the draft version it showed."),
)
