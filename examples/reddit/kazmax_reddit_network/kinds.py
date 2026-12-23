"""The network id, kinds, the reply action, floors and held ids.

Reddit's terms pages refused automated reading on 23 December 2026 (see
TERMS.md). Every floor below is the strict reading of this module's own brief
and of rules recalled from memory. None was confirmed against Reddit's page.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

#: Reddit has no webhook for mentions or comment replies.
INTAKE = "polling"

NETWORKS = (
    Declaration("reddit.network", B("Reddit", "ريديت")),
)

INTERACTION_KINDS = (
    Declaration("reddit.mention", B("A mention", "إشارة")),
    Declaration("reddit.comment_reply", B("An answer to our post or comment", "رد على منشورنا أو تعليقنا")),
)

#: The interaction kinds that show a person engaged first.
ENGAGED_KINDS = ("reddit.mention", "reddit.comment_reply")

ACTION_KINDS = (
    Declaration("reddit.reply", B("Reply", "رد")),
)

FLOW_ACTIONS = (
    Declaration("reddit.reply", B("Reply", "رد")),
)

PUBLIC_ACTIONS = (
    Declaration("reddit.reply", B("Reply", "رد")),
)

_NOT_READ = (
    " Source https://redditinc.com/policies/data-api-terms and Reddit's Responsible Builder "
    "Policy: NOT READ, the pages refused on 23 December 2026. A person must confirm it."
)

FLOORS = (
    Declaration(
        "reddit.floor.engaged_first",
        B("Answer only a person who engaged first", "لا نرد إلا على من بادر بالتفاعل"),
        "A reply answers a stored mention or a stored answer to us." + _NOT_READ,
    ),
    Declaration(
        "reddit.floor.opted_out",
        B("Never answer a person who opted out", "لا نرد على من طلب التوقف"),
        "A person who wrote an opt-out word gets no further reply." + _NOT_READ,
    ),
)

HELD = (
    Declaration(
        "reddit.held.private_message",
        B("Private messages stay off.", "الرسائل الخاصة متوقفة."),
    ),
    Declaration(
        "reddit.held.publish",
        B("Starting new posts stays off.", "إنشاء منشورات جديدة متوقف."),
    ),
)

ACTION_METHODS = (
    ("reddit.reply", "reply", "in_reply_to"),
    ("conversations.reply", "reply", "in_reply_to"),
)
