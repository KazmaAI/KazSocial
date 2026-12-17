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


def publish_image(ctx: Context, account: str, image_url: str, caption: str = "") -> None:
    """Publish one image. JPEG only. No shopping tags and no filters."""
    del ctx, account, image_url, caption
    not_wired("instagram.publish.image")


def publish_carousel(ctx: Context, account: str, children: str, caption: str = "") -> None:
    """Publish a carousel of up to 20 images or videos. It counts as one post."""
    del ctx, account, children, caption
    not_wired("instagram.publish.carousel")


def publish_reel(ctx: Context, account: str, video_url: str, caption: str = "") -> None:
    """Publish a reel (media_type REELS)."""
    del ctx, account, video_url, caption
    not_wired("instagram.publish.reel")


def publish_story(ctx: Context, account: str, media_url: str, media_type: str) -> None:
    """Publish a story (media_type STORIES)."""
    del ctx, account, media_url, media_type
    not_wired("instagram.publish.story")


def publishing_limit(ctx: Context, account: str) -> None:
    """Read the account's content_publishing_limit. It does not publish."""
    del ctx, account
    not_wired("instagram.publishing_limit")


def reply_comment(ctx: Context, account: str, comment_id: str, message: str) -> None:
    """Reply in public. Only a top-level comment. A reply to a reply joins that comment."""
    del ctx, account, comment_id, message
    not_wired("instagram.comment.reply")


def hide_comment(ctx: Context, account: str, comment_id: str, hidden: bool) -> None:
    """Hide or unhide a comment."""
    del ctx, account, comment_id, hidden
    not_wired("instagram.comment.hide")


def delete_comment(ctx: Context, account: str, comment_id: str) -> None:
    """Delete a comment."""
    del ctx, account, comment_id
    not_wired("instagram.comment.delete")


def reply_mention(
    ctx: Context, account: str, media_id: str, message: str, comment_id: str = "",
) -> None:
    """Reply to a caption mention, or to a comment mention when comment_id is set."""
    del ctx, account, media_id, message, comment_id
    not_wired("instagram.mention.reply")


def read_media_insights(ctx: Context, account: str, media_id: str) -> None:
    """Read insights for one media object. Story metrics last about 24 hours."""
    del ctx, account, media_id
    not_wired("instagram.insights.media")


def read_account_insights(ctx: Context, account: str) -> None:
    """Read insights for the professional account."""
    del ctx, account
    not_wired("instagram.insights.account")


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
    Declaration(
        "instagram.mention.comment",
        B("A mention in a comment", "إشارة في تعليق")),
    Declaration(
        "instagram.mention.caption",
        B("A mention in a caption", "إشارة في وصف")),
    Declaration(
        "instagram.story.mention",
        B("A story mention", "إشارة في قصة")),
    Declaration(
        "instagram.story.reply",
        B("A reply to a story", "رد على قصة")),
)

ACTION_KINDS = (
    Declaration(
        "instagram.private_reply",
        B("One private reply to a comment",
          "رد خاص واحد على تعليق")),
    Declaration(
        "instagram.publish.image",
        B("Publish an image", "نشر صورة")),
    Declaration(
        "instagram.publish.carousel",
        B("Publish a carousel", "نشر مجموعة")),
    Declaration(
        "instagram.publish.reel",
        B("Publish a reel", "نشر ريل")),
    Declaration(
        "instagram.publish.story",
        B("Publish a story", "نشر قصة")),
    Declaration(
        "instagram.comment.reply",
        B("Reply to a comment in public", "رد علني على تعليق")),
    Declaration(
        "instagram.comment.hide",
        B("Hide a comment", "إخفاء تعليق")),
    Declaration(
        "instagram.comment.delete",
        B("Delete a comment", "حذف تعليق")),
    Declaration(
        "instagram.mention.reply",
        B("Reply to a mention", "رد على إشارة")),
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
        "instagram.floor.publishing_limit",
        B("Do not pass the publishing limit",
          "لا تتجاوز حد النشر"),
        "Content Publishing, Rate Limit, updated 20 Oct 2026: 100 API-published "
        "posts in a 24-hour moving period. A carousel counts as one post. "
        "The carousel limitations on the same page say 50. The account's "
        "content_publishing_limit endpoint is what a send checks."),
    Declaration(
        "instagram.floor.no_hidden_reply",
        B("Do not reply to a hidden comment",
          "لا رد على تعليق مخفي"),
        "IG Comment Replies: a reply to a hidden comment is not allowed."),
    Declaration(
        "instagram.floor.no_live_public_reply",
        B("No public reply to a live comment",
          "لا رد علني على تعليق بث"),
        "A live comment is answered with a private reply, not a public one."),
    Declaration(
        "instagram.floor.no_story_media_cache",
        B("Do not store story-mention media",
          "لا تخزين لوسائط إشارة القصة"),
        "Story Mention: do not store or cache the media. The CDN URL may be kept."),
)
