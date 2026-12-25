"""Options for Instagram."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "networks.instagram"


def _o(
    option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "",
    status: Status = Status.STUB,
) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action,
                  status=status)


_CLASS = "kazsocial.modules.networks.instagram.adapters.network:InstagramNetwork"


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _AREA, B(en, ar), "table:" + table,
                  notes=f"The {table} table (docs/06-architecture.md).")


OPTIONS = (
    _o("instagram.network", "Instagram", "إنستغرام",
       _CLASS, "Official HTTP API. A method with its own stub option is not wired.",
       status=Status.WIRED),
    *(
        _o(f"instagram.network.{name}", en, ar, f"{_CLASS}.{name}", notes=note)
        for name, en, ar, note in (
            ("fetch_new", "Poll Instagram", "استطلاع إنستغرام", "Messages arrive by webhook."),
            ("deletions", "List Instagram deletions", "سرد محذوفات إنستغرام",
             "No page read offers a list. An unsent message arrives by webhook."),
        )
    ),
    _o("instagram.actions", "Instagram actions", "إجراءات إنستغرام",
       "kazsocial.modules.networks.instagram.adapters.network:InstagramActions",
       "Hide, the publishing limit and insights. Publish, reply and delete are NetworkPort."),
    _o("instagram.deletion", "Clear a deletion on Instagram",
       "مسح حذف على إنستغرام",
       "kazsocial.modules.networks.instagram.kinds:on_network_deletion",
       "No content copy is stored here."),
    _table("instagram.table.account_details", "instagram_account_details",
           "Instagram account details", "تفاصيل حساب إنستغرام"),
    _o("instagram.approval.private_reply",
       "Approval: One private reply to a comment",
       "اعتماد: رد خاص واحد على تعليق",
       "kazsocial.modules.networks.instagram.kinds:ACTION_KINDS",
       action="instagram.private_reply"),
    _o("instagram.publish.image", "Publish an image", "نشر صورة",
       "kazsocial.modules.networks.instagram.ports:InstagramPublish",
       "NetworkPort.publish, extras instagram_publish. No flow writes that extra.",
       action="instagram.publish.image"),
    _o("instagram.publish.carousel", "Publish a carousel", "نشر مجموعة",
       "kazsocial.modules.networks.instagram.ports:InstagramPublish",
       "NetworkPort.publish, extras instagram_publish. No flow writes that extra.",
       action="instagram.publish.carousel"),
    _o("instagram.publish.reel", "Publish a reel", "نشر ريل",
       "kazsocial.modules.networks.instagram.ports:InstagramPublish",
       "NetworkPort.publish, extras instagram_publish.",
       action="instagram.publish.reel"),
    _o("instagram.publish.story", "Publish a story", "نشر قصة",
       "kazsocial.modules.networks.instagram.ports:InstagramPublish",
       "NetworkPort.publish, extras instagram_publish. No flow writes that extra.",
       action="instagram.publish.story"),
    _o("instagram.publishing_limit", "Publishing limit", "حد النشر",
       "kazsocial.modules.networks.instagram.ports:InstagramPort.publishing_limit",
       "Reads content_publishing_limit. It does not publish."),
    _o("instagram.comment.reply", "Reply to a comment in public", "رد علني على تعليق",
       "kazsocial.modules.conversations.ports:NetworkPort.reply",
       "NetworkPort.reply. The comment id is in_reply_to.",
       action="instagram.comment.reply", status=Status.WIRED),
    _o("instagram.comment.hide", "Hide a comment", "إخفاء تعليق",
       "kazsocial.modules.networks.instagram.ports:InstagramPort.hide_comment",
       action="instagram.comment.hide"),
    _o("instagram.comment.delete", "Delete a comment", "حذف تعليق",
       "kazsocial.modules.conversations.ports:NetworkPort.delete",
       "NetworkPort.delete. external_id is the comment.",
       action="instagram.comment.delete", status=Status.WIRED),
    _o("instagram.mention.reply", "Reply to a mention", "رد على إشارة",
       "kazsocial.modules.networks.instagram.ports:InstagramReply",
       "NetworkPort.reply, extras instagram_reply. No flow writes that extra.",
       action="instagram.mention.reply"),
    _o("instagram.insights.media", "Media insights", "قراءات الوسائط",
       "kazsocial.modules.networks.instagram.ports:InstagramPort.read_media_insights",
       "GET media insights. Story metrics last about 24 hours."),
    _o("instagram.insights.account", "Account insights", "قراءات الحساب",
       "kazsocial.modules.networks.instagram.ports:InstagramPort.read_account_insights",
       "GET account insights."),
    _o("instagram.floor.engaged_first",
       "Reply only after the person acts",
       "الرد فقط بعد أن يتصرف الشخص",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.standard_window",
       "A free-form reply only inside the reply window",
       "رد حر فقط داخل نافذة الرد",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.human_agent",
       "The human-agent tag is a person, manually",
       "وسم الوكيل البشري لشخص، يدويًا",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.disclosure",
       "Say when the reply is automated",
       "اذكر متى يكون الرد آليًا",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.one_private_reply",
       "One private reply to a comment",
       "رد خاص واحد على تعليق",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.no_news_or_sponsor",
       "No news, sponsored or one-time notification",
       "لا أخبار ولا إعلان مدفوع ولا إشعار لمرة واحدة",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.human_escalation",
       "A person can take over the conversation",
       "يمكن لشخص أن يتولى المحادثة",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.publishing_limit",
       "Do not pass the publishing limit",
       "لا تتجاوز حد النشر",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.no_hidden_reply",
       "Do not reply to a hidden comment",
       "لا رد على تعليق مخفي",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.no_live_public_reply",
       "No public reply to a live comment",
       "لا رد علني على تعليق بث",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
    _o("instagram.floor.no_story_media_cache",
       "Do not store story-mention media",
       "لا تخزين لوسائط إشارة القصة",
       "kazsocial.modules.networks.instagram.kinds:FLOORS", status=Status.WIRED),
)
