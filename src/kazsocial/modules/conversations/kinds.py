"""The kinds every network maps onto: what people do, and what the account does.

A network module maps its own events onto these interaction kinds, and may
register kinds of its own (docs/08-modules.md, "Closed lists become registries").
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration
from kazsocial.modules.conversations.ports import PRIVATE_OPT_OUT_WORDS

INTERACTION_KINDS = (
    Declaration("conversations.mention", B("A mention of the account", "إشارة إلى الحساب")),
    Declaration("conversations.summon", B("A summon: the account is asked to answer someone else's post",
                                          "استدعاء: يُطلب من الحساب الرد على منشور لشخص آخر")),
    Declaration("conversations.public_reply", B("A public reply to the account", "رد علني على الحساب")),
    Declaration("conversations.quote", B("A quote of the account's post", "اقتباس لمنشور الحساب")),
    Declaration("conversations.private_message", B("A private message", "رسالة خاصة")),
    Declaration("conversations.reaction", B("A reaction, such as a like", "تفاعل، مثل الإعجاب")),
)

ACTION_KINDS = (
    Declaration("conversations.publish", B("Publish something new", "نشر محتوى جديد")),
    Declaration("conversations.reply", B("Reply in public", "الرد علنًا")),
    Declaration("conversations.send_private", B("Send a private message", "إرسال رسالة خاصة")),
    Declaration("conversations.delete", B("Delete something the account published",
                                          "حذف محتوى نشره الحساب")),
    Declaration("conversations.react", B("React, such as a like", "تفاعل، مثل الإعجاب")),
    Declaration("conversations.repost", B("Repost", "إعادة النشر")),
    Declaration("conversations.follow", B("Follow or unfollow", "متابعة أو إلغاء المتابعة")),
)

#: Acts visible outside the organisation. A private send is not one of these.
#: The profiles installer copies this list. Governor does not keep its own.
PUBLIC_ACTIONS = (
    Declaration("conversations.publish", B("Publish something new", "نشر محتوى جديد")),
    Declaration("conversations.reply", B("Reply in public", "الرد علنًا")),
    Declaration("conversations.delete", B("Delete something the account published",
                                          "حذف محتوى نشره الحساب")),
    Declaration("conversations.react", B("React, such as a like", "تفاعل، مثل الإعجاب")),
    Declaration("conversations.repost", B("Repost", "إعادة النشر")),
    Declaration("conversations.follow", B("Follow or unfollow", "متابعة أو إلغاء المتابعة")),
)

#: Acts inside the organisation only, such as a private message.
PRIVATE_ACTIONS = (
    Declaration("conversations.send_private", B("Send a private message", "إرسال رسالة خاصة")),
)


def require_action(registries: object, action_id: str) -> None:
    """Refuse *action_id* unless ACTION_KINDS, in some installed module, registers it."""
    from kazsocial.kernel.registry import RegistryKind, require

    require(registries, RegistryKind.ACTION_KINDS, action_id,
            message="That action is not registered.", reason="unregistered_action")


def require_stored_action(registries: object, row: object) -> None:
    """Refuse a draft or a publication whose action id is not registered."""
    from kazsocial.modules.conversations.ports import Draft, Publication

    if isinstance(row, (Draft, Publication)):
        require_action(registries, row.action)


#: The same words on every network that has private messages. An organisation may add words.
FLOORS = (
    Declaration(
        "conversations.floor.private_opt_out",
        B("Opt-out words stop private messages", "كلمات إيقاف الرسائل الخاصة توقفها"),
        "The words are " + ", ".join(sorted(PRIVATE_OPT_OUT_WORDS))
        + ". An organisation may add words. It cannot remove these. In a message a "
        "person sends, unsubscribe and an organisation's word count at its start; "
        "the other words count when nothing but punctuation or a courtesy is beside them.",
    ),
    Declaration(
        "conversations.floor.reply_window",
        B("A free-form private reply only inside the reply window",
          "الرد الخاص الحر فقط داخل نافذة الرد"),
        "After reply_window_ends_at, only a template the network approved may be sent.",
    ),
)
