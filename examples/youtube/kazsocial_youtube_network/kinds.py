"""The network id, kinds, public actions, floors and held ids."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

#: Comments have no webhook: they are polled.
INTAKE = "polling"

_POLICY = "https://developers.google.com/youtube/terms/developer-policies, read 24 December 2026."


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("youtube.deletion")


NETWORKS = (
    Declaration("youtube.network", B("YouTube", "يوتيوب")),
)

#: A comment is reported as conversations.mention: it is under the organisation's
#: video, so it is addressed to it. youtube.removed is an event, not a message.
INTERACTION_KINDS: tuple[Declaration, ...] = ()

ACTION_KINDS = (
    Declaration("youtube.reply", B("Reply to a comment", "الرد على تعليق")),
)

FLOW_ACTIONS = (
    Declaration("youtube.reply", B("Reply to a comment", "الرد على تعليق")),
)

PUBLIC_ACTIONS = (
    Declaration("youtube.reply", B("Reply to a comment", "الرد على تعليق")),
)

FLOORS = (
    Declaration(
        "youtube.floor.consent",
        B("No automated comment without the channel owner's express consent",
          "لا تعليق آليا دون موافقة صريحة من صاحب القناة"),
        "Developer Policies III.I.2 and III.E.3.4: " + _POLICY,
    ),
    Declaration(
        "youtube.floor.engaged",
        B("Reply only to a person who commented", "الرد على من علّق فقط"),
        "Developer Policies III.I.2 (the stricter reading): " + _POLICY,
    ),
)

HELD: tuple[Declaration, ...] = ()

ACTION_METHODS = (
    ("youtube.reply", "reply", "in_reply_to"),
    ("conversations.reply", "reply", "in_reply_to"),
)
