"""Flow triggers and actions. A later module adds its own under its own prefix.

A mention and a private message are not triggers of their own. They are
interaction kinds on the one trigger ``flows.interaction``. A platform module
registers extra triggers, such as ``x.summon``, in step 6.
"""

from __future__ import annotations

from typing import NoReturn

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

FLOW_TRIGGERS = (
    Declaration("flows.interaction", B("An interaction arrived", "وصل تفاعل"),
                "Any network. The interaction kind is a condition."),
    Declaration("flows.scheduled_post", B("A scheduled post", "منشور مجدول")),
    Declaration("flows.campaign", B("A campaign", "حملة")),
    Declaration("flows.member_request", B("A member's request", "طلب من أحد الأعضاء")),
    Declaration("flows.api", B("The API", "واجهة البرمجة")),
    Declaration("flows.evaluation", B("An evaluation", "تقييم")),
    Declaration("flows.replay", B("A replay", "إعادة تشغيل")),
)

FLOW_ACTIONS = (
    Declaration("flows.answer", B("Answer in public", "الرد علنًا"),
                "A question. Asks the governor, then publishes with a permit."),
    Declaration("flows.publish", B("Publish a new post", "نشر منشور جديد"),
                "A member's own post. Always asks a person first."),
    Declaration("flows.draft", B("Draft for a person", "مسودة لشخص"),
                "A task, such as 'draft a post'. No public reply."),
    Declaration("flows.send_private", B("Send a private message", "إرسال رسالة خاصة"),
                "Only after the person wrote first."),
    Declaration("flows.tag", B("Tag the person", "وسم الشخص"),
                "Needs a consent record. Refuses a sensitive trait."),
    Declaration("flows.handoff", B("Hand to a person", "إحالة إلى شخص")),
    Declaration("flows.notify", B("Notify a member", "إشعار أحد الأعضاء")),
)


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> NoReturn:
    """Handler for a deletion on a network. The payload has no content.

    The row change is the trigger ``conv_network_deletions_flows``.
    """
    del ctx, network, account, external_id, kind, when
    not_wired("flows.deletion.answer")


def require_flow_action(registries: object, action_id: str) -> None:
    """Refuse *action_id* unless FLOW_ACTIONS, in some installed module, registers it.

    ``flows.action_id`` is text. The answer-slot rules in the migration name
    ``flows.answer`` and ``flows.send_private`` only. They are not the list.
    """
    from kazsocial.kernel.registry import RegistryKind, require

    require(registries, RegistryKind.FLOW_ACTIONS, action_id,
            message="That flow action is not registered.", reason="unregistered_action")
