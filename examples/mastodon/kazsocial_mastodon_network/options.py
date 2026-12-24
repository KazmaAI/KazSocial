"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_AREA = "mastodon.network"
_PKG = "kazsocial_mastodon_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action)


OPTIONS = (
    _py("mastodon.network", "Mastodon", "ماستودون",
        f"{_PKG}.adapters.network:MastodonNetwork",
        "NetworkPort. fetch_new, reply and send_private are wired. "
        "Other platform methods raise NotWired."),
    _py("mastodon.deletion", "Clear a deletion", "مسح حذف",
        f"{_PKG}.kinds:on_network_deletion",
        "The SQL trigger listens for kind and lifted_at."),
    _py("mastodon.mention", "A mention", "إشارة",
        f"{_PKG}.kinds:INTERACTION_KINDS"),
    _py("mastodon.direct", "A direct mention", "إشارة مباشرة",
        f"{_PKG}.kinds:INTERACTION_KINDS",
        "Private. The migration inserts the kind."),
    _py("mastodon.followers_only", "A followers-only mention", "إشارة للمتابعين",
        f"{_PKG}.kinds:INTERACTION_KINDS",
        "Private. The migration inserts the kind."),
    _py("mastodon.publish", "Publish", "نشر",
        f"{_PKG}.kinds:HELD",
        "Held. NetworkPort.publish raises NotWired.", action="mastodon.publish"),
    _py("mastodon.reply", "Reply", "رد",
        f"{_PKG}.adapters.network:post_reply",
        "Wired. NetworkPort.reply. A public action.", action="mastodon.reply"),
    _py("mastodon.send_private", "Send a private reply", "إرسال رد خاص",
        f"{_PKG}.adapters.network:post_private",
        "Wired. NetworkPort.send_private. Not a public action.", action="mastodon.send_private"),
    _py("mastodon.fetch", "Fetch mentions", "جلب الإشارات",
        f"{_PKG}.adapters.network:fetch_mentions",
        "Wired. NetworkPort.fetch_new polls mention notifications."),
    _py("mastodon.floor.engaged_first", "Reply only after a mention", "الرد بعد الإشارة فقط",
        f"{_PKG}.kinds:FLOORS"),
    _py("mastodon.floor.no_uninvited_mention", "No uninvited mention", "بلا إشارة غير مدعوة",
        f"{_PKG}.kinds:FLOORS"),
    _py("mastodon.floor.bot_flag", "Bot flag", "وسم الحساب الآلي",
        f"{_PKG}.kinds:FLOORS"),
    _py("mastodon.floor.server_rules", "Server rules", "قواعد الخادم",
        f"{_PKG}.kinds:FLOORS"),
    Option("mastodon.table.notes", _AREA, B("Stored notes", "ملاحظات مخزنة"),
           "table:mastodon_notes"),
)
