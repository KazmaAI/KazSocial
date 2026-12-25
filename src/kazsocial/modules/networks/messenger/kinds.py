"""What Messenger registers: the network, its kinds and its floors.

A network id is dotted. ``messenger.network`` is the id. Content shared with other
networks lives in conversations. This module stores no copy of it.
"""

from __future__ import annotations

from datetime import timedelta
from typing import NoReturn

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> NoReturn:
    """Handler for a deletion on Messenger. The payload has no content.

    The row change is the trigger ``conv_network_deletions_messenger``.
    This module stores no content copy, so the trigger does not restore text.
    """
    del ctx, network, account, external_id, kind, when
    not_wired("messenger.deletion")


NETWORKS = (
    Declaration("messenger.network", B("Messenger", "ماسنجر")),
)

INTERACTION_KINDS = (
    Declaration(
        "messenger.message",
        B("A message from the person",
          "رسالة من الشخص")),
)

ACTION_KINDS = (
    Declaration(
        "messenger.human_agent",
        B("A person replies within 7 days",
          "شخص يرد خلال 7 أيام")),
    Declaration(
        "messenger.private_reply",
        B("One private reply to a comment",
          "رد خاص واحد على تعليق")),
)

FLOORS = (
    Declaration(
        "messenger.floor.engaged_first",
        B("Reply only after the person acts",
          "الرد فقط بعد أن يتصرف الشخص"),
        "A message, a button, an ad, a plugin or a reaction can open the window."),
    Declaration(
        "messenger.floor.standard_window",
        B("A free-form reply only inside the reply window",
          "رد حر فقط داخل نافذة الرد"),
        "Most actions open 24 hours. A Click-to-Messenger first message may open 7 days."),
    Declaration(
        "messenger.floor.human_agent",
        B("The human-agent tag is a person, manually",
          "وسم الوكيل البشري لشخص، يدويًا"),
        "It extends the window to 7 days. Automation does not use the tag."),
    Declaration(
        "messenger.floor.disclosure",
        B("Say when the reply is automated",
          "اذكر متى يكون الرد آليًا"),
        "At the start, after a long gap, and when a person hands the chat to automation."),
    Declaration(
        "messenger.floor.respond_quickly",
        B("An automated bot answers within 30 seconds",
          "الروبوت الآلي يجيب خلال 30 ثانية"),
        "Text, quick replies, buttons and the menu. Not Get Started. Not a hybrid bot."),
    Declaration(
        "messenger.floor.one_private_reply",
        B("One private reply to a comment",
          "رد خاص واحد على تعليق"),
        "Within 7 days of a comment or a visitor post on the Page."),
    Declaration(
        "messenger.floor.one_time_notice",
        B("One follow-up after the person asks",
          "متابعة واحدة بعد أن يطلب الشخص"),
        "The token is used once and expires within a year. Not available on Instagram."),
)

INTAKE = "webhook"

#: Policy overview, read 25 December 2026: 24 hours. A Click-to-Messenger first
#: message may get 7 days; the module keeps the shorter window.
STANDARD_WINDOW = timedelta(hours=24)

#: Messenger has no public reply: an answer is a private send.
ACTION_METHODS = (
    ("conversations.send_private", "send_private", "conversation"),
)
SEND_ACTIONS = tuple(item[0] for item in ACTION_METHODS)
