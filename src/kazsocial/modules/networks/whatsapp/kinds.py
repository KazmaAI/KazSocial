"""What WhatsApp registers: the network, its kinds and its floors.

A network id is dotted. ``whatsapp.network`` is the id. Content shared with other
networks lives in conversations. This module stores no copy of it.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import NoReturn

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration
from kazsocial.modules.conversations.ports import EventEffect


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> NoReturn:
    """Handler for a deletion on WhatsApp. The payload has no content.

    The row change is the trigger ``conv_network_deletions_whatsapp``.
    This module stores no content copy, so the trigger does not restore text.
    """
    del ctx, network, account, external_id, kind, when
    not_wired("whatsapp.deletion")


NETWORKS = (
    Declaration("whatsapp.network", B("WhatsApp", "واتساب")),
)

INTERACTION_KINDS = (
    Declaration(
        "whatsapp.message",
        B("A message from the person",
          "رسالة من الشخص")),
    Declaration(
        "whatsapp.call",
        B("A call from the person",
          "مكالمة من الشخص")),
)

#: Events, not messages. A revoke arrives only for numbers shared with the
#: WhatsApp Business app (webhooks/reference/messages/revoke). "stop" and
#: "resume" are the marketing preference (webhooks/reference/user_preferences).
#: Read 25 December 2026. A stop here blocks every send until the person writes:
#: stricter than "marketing only".
EVENT_EFFECTS = MappingProxyType({
    "whatsapp.delivery_failed": EventEffect.DELIVERY_FAILED,
    "whatsapp.revoke": EventEffect.DELETES,
    "whatsapp.marketing_stop": EventEffect.BLOCKS,
    "whatsapp.marketing_resume": EventEffect.UNBLOCKS,
})
UNBLOCKING_KINDS = frozenset({"whatsapp.message", "whatsapp.call"})

ACTION_KINDS = (
    Declaration(
        "whatsapp.send_template",
        B("Send an approved template",
          "إرسال قالب معتمد")),
)

FLOORS = (
    Declaration(
        "whatsapp.floor.opt_in",
        B("No send without opt-in",
          "لا إرسال دون موافقة"),
        "A person writing first is not opt-in for a later proactive message."),
    Declaration(
        "whatsapp.floor.customer_window",
        B("A free-form reply only inside the reply window",
          "رد حر فقط داخل نافذة الرد"),
        "A message or a call opens 24 hours and resets when the person messages or calls."),
    Declaration(
        "whatsapp.floor.template_approved",
        B("Outside the window, only an approved template",
          "خارج النافذة، قالب معتمد فقط"),
        "The template status is approved and approved_at is set."),
    Declaration(
        "whatsapp.floor.no_general_assistant",
        B("No general-purpose assistant",
          "لا مساعد عام"),
        "AI Providers may offer one only where Meta must allow it. KazSocial does not."),
    Declaration(
        "whatsapp.floor.opt_out",
        B("A stop request ends further sends",
          "طلب الإيقاف ينهي الإرسال"),
        "The shared opt-out words apply. A stop made off WhatsApp is honoured too."),
    Declaration(
        "whatsapp.floor.no_impersonation",
        B("Do not impersonate another business",
          "لا انتحال لعمل آخر"),
        "Business Messaging Policy, 23 Sep 2026, section 1."),
    Declaration(
        "whatsapp.floor.human_escalation",
        B("Automation has a way to reach a person",
          "للأتمتة طريق إلى شخص"),
        "Section 2: in-chat transfer, phone, email, web, a store, or a support form."),
    Declaration(
        "whatsapp.floor.data_for_messaging",
        B("Use WhatsApp data only to message that person",
          "بيانات واتساب للمراسلة مع ذلك الشخص فقط"),
        "Section 3: other than the thread, only what the conversation needs."),
    Declaration(
        "whatsapp.floor.no_sensitive_identifiers",
        B("Do not ask for a full card, account or identity number",
          "لا طلب لرقم بطاقة أو حساب أو هوية كامل"),
        "Section 3."),
    Declaration(
        "whatsapp.floor.no_health",
        B("No health information where the law forbids it",
          "لا معلومات صحية حيث يمنعها النظام"),
        "Section 3: no telemedicine or health data where the rules forbid it."),
    Declaration(
        "whatsapp.floor.no_forward_chat",
        B("Do not forward one customer's chat to another",
          "لا إعادة توجيه محادثة عميل إلى عميل آخر"),
        "Section 3."),
    Declaration(
        "whatsapp.floor.prohibited_use",
        B("No prohibited organisation, activity or good",
          "لا جهة أو نشاط أو سلعة محظورة"),
        "Section 4, including the listed goods. Section 5 is the narrow exception."),
    Declaration(
        "whatsapp.floor.government_use",
        B("Political and security use is refused",
          "الاستخدام السياسي والأمني مرفوض"),
        "A government entity uses a Solution Provider. Parties, campaigns, "
        "law enforcement, the military and intelligence are prohibited."),
)

INTAKE = "webhook"

#: WhatsApp has no public reply, so no public action is bound.
ACTION_METHODS = (
    ("conversations.send_private", "send_private", "person"),
)
