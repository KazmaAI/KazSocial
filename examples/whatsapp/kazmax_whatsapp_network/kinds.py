"""The network id, kinds, events, floors and held ids.

Sources read 23 December 2026:

* P  https://whatsappbusiness.com/policy/ (WhatsApp Business Messaging Policy)
* T  https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform
     (last updated 23 September 2026)
* S  https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

INTAKE = "webhook"

NETWORK = "wacloud.network"
SEND = "conversations.send_private"
MESSAGE = "wacloud.message"
OPT_OUT = "wacloud.opt_out"
OPT_IN = "wacloud.opt_in"
DELETED = "wacloud.deleted"


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("wacloud.deletion")


NETWORKS = (
    Declaration(NETWORK, B("Whatsapp", "واتساب")),
)

INTERACTION_KINDS = (
    Declaration(MESSAGE, B("A message", "رسالة")),
)

FLOORS = (
    Declaration(
        "wacloud.floor.reply_only",
        B("Answer only a person who wrote first", "الرد فقط على من كتب أولا"),
        "P (opt-in) and S (a person's message opens the conversation). Stricter reading: "
        "this module never starts a conversation. Read 23 December 2026.",
    ),
    Declaration(
        "wacloud.floor.service_window",
        B("Free-form replies only for 24 hours after the person's last message",
          "الرد الحر خلال 24 ساعة فقط بعد آخر رسالة من الشخص"),
        "P and S: outside the window only approved templates. Templates are not supported "
        "here, so outside the window nothing is sent. Read 23 December 2026.",
    ),
    Declaration(
        "wacloud.floor.opt_out",
        B("Never write to a person who opted out or blocked", "لا مراسلة لمن أوقف الرسائل أو حظر"),
        "P: honour requests to block, discontinue or opt out. Read 23 December 2026.",
    ),
    Declaration(
        "wacloud.floor.human_path",
        B("A path to a person must be stated", "يجب توفير طريق للتواصل مع إنسان"),
        "P: automation needs prompt, clear and direct escalation paths. The floor needs a "
        "monitored contact address. Read 23 December 2026.",
    ),
)

HELD = (
    Declaration(
        "wacloud.held.templates",
        B("Template messages stay off until they can be supported",
          "رسائل القوالب متوقفة إلى أن يمكن دعمها"),
    ),
)

#: Only the shared private send. WhatsApp has no public post or reply.
ACTION_METHODS = (
    (SEND, "send_private", "conversation"),
)
