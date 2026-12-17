"""What Instagram registers: the network, its kinds and its floors.

A network id is dotted. ``instagram.network`` is the id. Content shared with other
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
    """Handler for a deletion on Instagram. The payload has no content.

    The row change is the trigger ``conv_network_deletions_instagram``.
    This module stores no content copy, so the trigger does not restore text.
    """
    del ctx, network, account, external_id, kind, when
    not_wired("instagram.deletion")


NETWORKS = (
    Declaration("instagram.network", B("Instagram", "إنستغرام")),
)

INTERACTION_KINDS = (
    Declaration(
        "instagram.private_message",
        B("A private message",
          "رسالة خاصة")),
    Declaration(
        "instagram.comment",
        B("A comment on the account",
          "تعليق على الحساب")),
)

ACTION_KINDS = (
    Declaration(
        "instagram.private_reply",
        B("One private reply to a comment",
          "رد خاص واحد على تعليق")),
)

FLOORS = (
    Declaration(
        "instagram.floor.engaged_first",
        B("Reply only after the person acts",
          "الرد فقط بعد أن يتصرف الشخص"),
        "A message, or the first message after a Click-to-Direct ad, opens the window."),
    Declaration(
        "instagram.floor.standard_window",
        B("A free-form reply only inside the reply window",
          "رد حر فقط داخل نافذة الرد"),
        "Most actions open 24 hours. A Click-to-Direct first message may open 7 days."),
    Declaration(
        "instagram.floor.human_agent",
        B("The human-agent tag is a person, manually",
          "وسم الوكيل البشري لشخص، يدويًا"),
        "It extends the window to 7 days. Automation does not use the tag."),
    Declaration(
        "instagram.floor.disclosure",
        B("Say when the reply is automated",
          "اذكر متى يكون الرد آليًا"),
        "At the start, after a long gap, and when a person hands the chat to automation."),
    Declaration(
        "instagram.floor.one_private_reply",
        B("One private reply to a comment",
          "رد خاص واحد على تعليق"),
        "Within 7 days of the comment. A live comment only during the broadcast."),
    Declaration(
        "instagram.floor.no_news_or_sponsor",
        B("No news, sponsored or one-time notification",
          "لا أخبار ولا إعلان مدفوع ولا إشعار لمرة واحدة"),
        "Those sends exist on Messenger. They are not on the Instagram Messaging API."),
    Declaration(
        "instagram.floor.human_escalation",
        B("A person can take over the conversation",
          "يمكن لشخص أن يتولى المحادثة"),
        "An automated experience must have a path to a human agent."),
    Declaration(
        "instagram.floor.no_public_post",
        B("No public feed post",
          "لا منشور في خلاصة عامة"),
        "Publish stays on NetworkPort for a network that has a feed. This module does not."),
)
