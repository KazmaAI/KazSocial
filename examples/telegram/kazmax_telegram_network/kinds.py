"""The network id, kinds, floors and held ids.

The pages these rest on were read on 23 December 2026. See TERMS.md.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

#: Telegram posts each update to the address set with setWebhook.
INTAKE = "webhook"

NETWORKS = (
    Declaration("telegram.network", B("Telegram", "تيليغرام")),
)

INTERACTION_KINDS = (
    Declaration("telegram.message", B("A private message", "رسالة خاصة")),
)

#: Every answer is the shared ``conversations.send_private``, already private.
ACTION_KINDS: tuple[Declaration, ...] = ()
FLOW_ACTIONS: tuple[Declaration, ...] = ()
PUBLIC_ACTIONS: tuple[Declaration, ...] = ()

FLOORS = (
    Declaration(
        "telegram.floor.person_wrote_first",
        B("Answer only a person who wrote first", "لا رد إلا على من كتب أولا"),
        "\"Bots can't start conversations with users. A user must either add them to a group or "
        "send them a message first.\" https://core.telegram.org/bots and section 5.2(b) of "
        "https://telegram.org/tos/bot-developers, read 23 December 2026.",
    ),
    Declaration(
        "telegram.floor.not_blocked",
        B("Never write to a person who blocked the bot", "لا مراسلة لمن حجب البوت"),
        "Our stricter reading of section 5.2(b) (no harassment or unsolicited messages) of "
        "https://telegram.org/tos/bot-developers, read 23 December 2026.",
    ),
)

HELD = (
    Declaration(
        "telegram.held.broadcast",
        B("Messages nobody asked for stay off", "تبقى الرسائل غير المطلوبة متوقفة"),
    ),
)

#: The action id, the port method, and the role that says which argument is passed.
ACTION_METHODS = (
    ("conversations.send_private", "send_private", "conversation"),
)
