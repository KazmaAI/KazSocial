"""The network id, kinds, actions, floors and held ids. Sources and dates: TERMS.md."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

#: How this module receives. The check reads this.
INTAKE = "webhook"


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("line.deletion")


NETWORKS = (Declaration("line.network", B("LINE", "لاين")),)

INTERACTION_KINDS = (
    Declaration("line.message", B("A message", "رسالة")),
    Declaration("line.follow", B("A follow or unblock", "متابعة أو إلغاء حظر")),
    Declaration("line.unfollow", B("A block", "حظر")),
)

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
        "LINE User Data Policy 3.2.11 and 3.3 (revised 2023-10-01), and Development guidelines, "
        "read 2026-12-22. LINE allows a push to any friend. "
        "This module takes the stricter reading.",
    ),
    Declaration(
        "line.floor.text_length",
        B("A text message holds at most 5000 characters",
          "الرسالة النصية لا تتجاوز 5000 حرف"),
        "Messaging API reference (validation error 'Length must be between 0 and 5000'), "
        "counted in UTF-16 code units (text character count page), read 2026-12-22.",
    ),
)

HELD = (
    Declaration(
        "line.held.broadcast",
        B("Broadcast, multicast and narrowcast stay off",
          "يبقى الإرسال الجماعي متوقفا"),
    ),
)

#: LINE gives no public reply, so conversations.reply is not bound. The runtime's approval
#: resume sends a private answer as conversations.send_private, so that one is bound too.
ACTION_METHODS = (
    ("line.send", "send_private", "conversation"),
    ("conversations.send_private", "send_private", "conversation"),
)
SEND_ACTIONS = tuple(item[0] for item in ACTION_METHODS)
