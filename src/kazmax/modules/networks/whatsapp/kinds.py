"""What WhatsApp registers: the network, its kinds and its floors.

A network id is dotted. ``whatsapp.network`` is the id. Content shared with other
networks lives in conversations. This module stores no copy of it.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration


def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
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
        "AI Providers may offer one only where Meta must allow it. KazmaX does not."),
    Declaration(
        "whatsapp.floor.opt_out",
        B("A stop request ends further sends",
          "طلب الإيقاف ينهي الإرسال"),
        "The shared opt-out words apply. A stop made off WhatsApp is honoured too."),
    Declaration(
        "whatsapp.floor.no_public_post",
        B("No public feed post",
          "لا منشور في خلاصة عامة"),
        "Publish stays on NetworkPort for a network that has a feed. This module does not."),
)
