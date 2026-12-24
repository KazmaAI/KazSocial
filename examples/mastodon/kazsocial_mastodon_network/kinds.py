"""The network id, kinds, public actions, floors and held ids.

Pages and the date are in the declaration notes. The record of the reading
is examples/mastodon/TERMS.md. Floors that the pages do not state are marked
as the stricter reading.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

#: How this module receives. The check reads this. One of polling, stream, webhook.
#: Mastodon documents a stream and a poll. This module polls.
INTAKE = "polling"

_READ = "Read 18 December 2026."


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("mastodon.deletion")


NETWORKS = (
    Declaration("mastodon.network", B("Mastodon", "ماستودون")),
)

INTERACTION_KINDS = (
    Declaration(
        "mastodon.mention",
        B("A mention", "إشارة"),
        "A mention whose visibility is public or unlisted. "
        "https://docs.joinmastodon.org/entities/Status/ " + _READ,
    ),
    Declaration(
        "mastodon.direct",
        B("A direct mention", "إشارة مباشرة"),
        "visibility direct. The statuses page calls this a private mention. "
        "https://docs.joinmastodon.org/methods/statuses/ " + _READ,
    ),
    Declaration(
        "mastodon.followers_only",
        B("A followers-only mention", "إشارة للمتابعين"),
        "visibility private. It is not a public mention. "
        "https://docs.joinmastodon.org/entities/Status/ " + _READ,
    ),
)

_PUBLISH = Declaration(
    "mastodon.publish",
    B("Publish", "نشر"),
    "Held. A new public status is not a reply to someone who wrote first. "
    "The pages do not forbid it. Stricter reading. "
    "https://docs.joinmastodon.org/methods/statuses/ " + _READ,
)

_REPLY = Declaration(
    "mastodon.reply",
    B("Reply", "رد"),
    "A public action. NetworkPort.reply. Visibility is the parent's, never wider. "
    "https://docs.joinmastodon.org/methods/statuses/ " + _READ,
)

_PRIVATE = Declaration(
    "mastodon.send_private",
    B("Send a private reply", "إرسال رد خاص"),
    "Not a public action. NetworkPort.send_private. visibility direct. "
    "https://docs.joinmastodon.org/methods/statuses/ " + _READ,
)

ACTION_KINDS = (_PUBLISH, _REPLY, _PRIVATE)

PUBLIC_ACTIONS = (_PUBLISH, _REPLY)

FLOORS = (
    Declaration(
        "mastodon.floor.engaged_first",
        B("Reply only after a mention", "الرد بعد الإشارة فقط"),
        "Stricter reading. The pages do not state this rule. A reply or a "
        "private reply is allowed only when the proposal names the mention. "
        "A publish is refused. https://docs.joinmastodon.org/methods/notifications/ "
        + _READ,
    ),
    Declaration(
        "mastodon.floor.no_uninvited_mention",
        B("No uninvited mention", "بلا إشارة غير مدعوة"),
        "Stricter reading. The pages do not state this rule. Text that contains "
        "@ is refused, so the status does not mention another account. "
        "https://docs.joinmastodon.org/entities/Status/ " + _READ,
    ),
    Declaration(
        "mastodon.floor.bot_flag",
        B("Bot flag", "وسم الحساب الآلي"),
        "Stricter reading. Account.bot and the update_credentials bot field "
        "describe the flag. The pages do not say a client must set it. "
        "Allowed only when the stored value is true. "
        "https://docs.joinmastodon.org/entities/Account/ " + _READ,
    ),
    Declaration(
        "mastodon.floor.server_rules",
        B("Server rules", "قواعد الخادم"),
        "Each server publishes its own rules. Allowed only when the stored "
        "acknowledgement is not empty. The covenant binds listed servers, not "
        "this client. https://docs.joinmastodon.org/methods/instance/ "
        "https://joinmastodon.org/covenant " + _READ,
    ),
)

HELD = (_PUBLISH,)
