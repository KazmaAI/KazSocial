"""The network id, kinds, actions, floors and held ids.

Every LINE fact here names the public page it was read on, 2026-12-23.
TERMS.md lists them.
"""

from __future__ import annotations

from types import MappingProxyType

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration
from kazsocial.modules.conversations.ports import EventEffect

_REFERENCE = "developers.line.biz/en/reference/messaging-api/"

#: How this module receives. The check reads this.
INTAKE = "webhook"

NETWORKS = (Declaration("line.network", B("LINE", "لاين")),)

#: What is answered. A follow, a block and an unsend are events, below.
INTERACTION_KINDS = (Declaration("line.message", B("A message", "رسالة")),)

#: Webhook Event Objects, "Follow event", "Unfollow event" and "Unsend event"
#: (developers.line.biz/en/reference/messaging-api/, read 2026-12-23). A follow
#: is a new friend or an unblock; an unfollow is a block.
EVENT_EFFECTS = MappingProxyType({
    "line.follow": EventEffect.UNBLOCKS,
    "line.unfollow": EventEffect.BLOCKS,
    "line.unsend": EventEffect.DELETES,
})
#: A person who writes again is not blocking the account.
UNBLOCKING_KINDS = frozenset({"line.message"})

#: A LINE chat is private. The one outward action is a private send.
ACTION_KINDS = (Declaration("line.send", B("Send a message", "إرسال رسالة")),)

PRIVATE_ACTIONS = (Declaration("line.send", B("Send a message", "إرسال رسالة")),)

FLOW_ACTIONS = (Declaration("line.send", B("Send a message", "إرسال رسالة")),)

PUBLIC_ACTIONS: tuple[Declaration, ...] = ()

FLOORS = (
    Declaration(
        "line.floor.answer_only",
        B("Only answer a person who wrote first",
          "لا يُرد إلا على من بادر بالكتابة"),
        f"{_REFERENCE}, 'Send push message', read 2026-12-23: LINE allows a push to any "
        "friend, whether or not they wrote. This module takes the stricter reading.",
    ),
    Declaration(
        "line.floor.text_length",
        B("A text message holds at most 5000 characters",
          "الرسالة النصية لا تتجاوز 5000 حرف"),
        f"{_REFERENCE} (text message object) and the text character count page: 5000, counted "
        "in UTF-16 code units, read 2026-12-23.",
    ),
    Declaration(
        "line.floor.not_blocked",
        B("Nothing is sent to a person who blocked the account",
          "لا يُرسل شيء إلى من حظر الحساب"),
        f"{_REFERENCE}, 'Send push message': LINE answers 200 and delivers nothing to a user "
        "who blocked the account, read 2026-12-23.",
    ),
)

HELD = (
    Declaration(
        "line.held.broadcast",
        B("Broadcast, multicast and narrowcast stay off",
          "يبقى الإرسال الجماعي متوقفا"),
    ),
)

#: The module's own action, and the shared private send that a flow drafts.
ACTION_METHODS = (
    ("line.send", "send_private", "conversation"),
    ("conversations.send_private", "send_private", "conversation"),
)
SEND_ACTIONS = tuple(item[0] for item in ACTION_METHODS)
