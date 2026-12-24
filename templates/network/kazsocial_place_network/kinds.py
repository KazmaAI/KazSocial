"""The network id, kinds, public actions, floors and held ids."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

#: How this module receives. The check reads this. One of polling, stream, webhook.
INTAKE = "polling"


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("place.deletion")


NETWORKS = (
    Declaration("place.network", B("Place", "مكان")),
)

INTERACTION_KINDS = (
    Declaration("place.mention", B("A mention", "إشارة")),
    Declaration("place.private_note", B("A private note", "ملاحظة خاصة")),
)

ACTION_KINDS = (
    Declaration("place.publish", B("Publish", "نشر")),
    Declaration("place.reply", B("Reply", "رد")),
)

#: The actions a flow may name. The module's own action is declared here too,
#: so a flow with action_id "place.reply" resolves to the bound adapter method.
FLOW_ACTIONS = (
    Declaration("place.reply", B("Reply", "رد")),
)

PUBLIC_ACTIONS = (
    Declaration("place.publish", B("Publish", "نشر")),
    Declaration("place.reply", B("Reply", "رد")),
)

FLOORS = (
    Declaration(
        "place.floor.one_rule",
        B("One rule", "قاعدة واحدة"),
        "A stated rule of this network. A profile cannot turn it off.",
    ),
)

HELD = (
    Declaration(
        "place.held.until_terms",
        B(
            "This action stays off until the network's terms are recorded.",
            "يبقى هذا الإجراء متوقفا حتى تُسجَّل شروط الشبكة.",
        ),
    ),
)

#: The runtime binding: the action id, the port method, and the role it plays.
#: The role says which arguments the dispatcher passes. The shared reply action
#: and the module's own reply both reach the one adapter method.
ACTION_METHODS = (
    ("place.publish", "publish", "new"),
    ("place.reply", "reply", "in_reply_to"),
    ("conversations.reply", "reply", "in_reply_to"),
)
