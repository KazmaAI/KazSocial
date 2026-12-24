"""The network id, kinds, actions, floors and held ids."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

#: Meta posts to one callback URL.
INTAKE = "webhook"

NETWORKS = (
    Declaration("igdm.network", B("Instagram", "إنستغرام")),
)

INTERACTION_KINDS = (
    Declaration("igdm.comment", B("A comment on our post", "تعليق على منشورنا")),
    Declaration("igdm.message", B("A direct message", "رسالة مباشرة")),
)

ACTION_KINDS = (
    Declaration("igdm.reply", B("Reply to a comment", "الرد على تعليق")),
    Declaration("igdm.private_reply", B("Private reply to a comment", "رد خاص على تعليق")),
)

FLOW_ACTIONS = (
    Declaration("igdm.reply", B("Reply to a comment", "الرد على تعليق")),
    Declaration("igdm.private_reply", B("Private reply to a comment", "رد خاص على تعليق")),
)

PUBLIC_ACTIONS = (
    Declaration("igdm.reply", B("Reply to a comment", "الرد على تعليق")),
)

PRIVATE_ACTIONS = (
    Declaration("igdm.private_reply", B("Private reply to a comment", "رد خاص على تعليق")),
)

FLOORS = (
    Declaration(
        "igdm.floor.engaged_first",
        B("Answer only a person who wrote first", "لا يُجاب إلا من كتب أولا"),
        "A user must have messaged the account first: developers.facebook.com/docs/instagram-platform/"
        "instagram-api-with-instagram-login/messaging-api, read 24 December 2026.",
    ),
    Declaration(
        "igdm.floor.reply_window",
        B("Meta's reply windows", "نوافذ الرد لدى ميتا"),
        "24 hours after a message (developers.facebook.com/devpolicy/ 5.6.1.a); one private reply "
        "within 7 days of a comment (developers.facebook.com/documentation/instagram-platform/"
        "private-replies). Read 24 December 2026.",
    ),
    Declaration(
        "igdm.floor.disclosure",
        B("A private message says it is automated", "الرسالة الخاصة تصرح بأنها آلية"),
        "The Send API page requires disclosure where law requires it, at the start of a thread and "
        "after a long gap, and recommends it elsewhere. The stricter reading is chosen: every "
        "private message says so. Read 24 December 2026.",
    ),
    Declaration(
        "igdm.floor.not_blocked",
        B("Do not write to a person who blocked us", "لا يُكتب لمن حظرنا"),
        "developers.facebook.com/devpolicy/ 5.2.b: honour a request to block or opt out at once. "
        "Read 24 December 2026.",
    ),
)

#: The 7-day human agent tag. Its parameter is not on the page read, so it stays off.
HELD = (
    Declaration(
        "igdm.held.human_agent",
        B("Human agent messages after 24 hours stay off", "رسائل الموظف بعد 24 ساعة متوقفة"),
    ),
)

#: The action id, the port method, and the role that says which id is passed.
ACTION_METHODS = (
    ("igdm.reply", "reply", "in_reply_to"),
    ("conversations.reply", "reply", "in_reply_to"),
    ("conversations.send_private", "send_private", "conversation"),
    ("igdm.private_reply", "send_private", "in_reply_to"),
)
