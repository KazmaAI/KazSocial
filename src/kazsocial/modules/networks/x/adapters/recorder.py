"""Records real X answers into a cassette for replay."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime, timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XApiResponse, XArticleRef, XArticleRequest, XAuthKind, XBookmarkFolder,
    XBookmarkFolderRef, XBotInfo, XBotRef, XBroadcastInfo, XBroadcastRef, XBroadcastRequest,
    XChatConversationInfo, XChatConversationRef, XChatEvent, XChatMessageRef, XChatRequestRef, XCommunityInfo,
    XCommunityRef, XCountGranularity, XCounts, XDeveloperAccount, XDmConversationRef, XDmEvent, XDmEventRef,
    XDmMessage, XFieldSet, XListInfo, XListRef, XListSpec, XMediaCategory, XMediaInfo, XMediaKey,
    XMediaMetadata, XMediaRef, XNativeDraft, XNativeDraftRef, XNewsRef, XNewsStory, XNoteInfo, XNoteRef,
    XNoteRequest, XPage, XPollInfo, XPollSpec, XPost, XPostAnalytics, XPostRef, XPostRequest, XReadOptions,
    XSpaceInfo, XSpaceRef, XStreamConnection, XStreamConnectionRef, XStreamEvent, XStreamPort, XStreamRule,
    XStreamRuleChange, XStreamRuleRef, XTokenGrant, XTrend, XTrendLocation, XUploadSession, XUsage,
    XUsageCredits, XUser, XUserRef, XWebhookRef, XWoeid,
)


class RecordingX(Adapter, XApiPort, XStreamPort):
    """Records X's answers for replay. Stub: every method raises NotWired.

    Passes calls to the official client and records requests and answers, with every
    token, secret and private field removed before the cassette is written.
    """

    option_id = "x.sim.record"

    # -- XApiPort ----------------------------------------------------------

    async def call(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
        params: Mapping[str, object] | None = None, body: Mapping[str, object] | None = None,
        *, auth: XAuthKind | None = None, effect_id: EffectId | None = None,
    ) -> XApiResponse:
        self._not_wired()

    async def call_pages(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
        params: Mapping[str, object] | None = None, *, max_pages: int = 1,
        auth: XAuthKind | None = None,
    ) -> tuple[XApiResponse, ...]:
        self._not_wired()

    async def download(
        self, ctx: Context, account_id: XAccountId, operation_id: str, params: Mapping[str, object],
    ) -> bytes:
        self._not_wired()

    async def developer_account(self, ctx: Context, account_id: XAccountId) -> XDeveloperAccount:
        self._not_wired()

    @tenantless
    async def openapi_spec(self) -> Mapping[str, object]:
        self._not_wired()

    async def create_post(
        self, ctx: Context, account_id: XAccountId, post: XPostRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def reply_to_post(
        self, ctx: Context, account_id: XAccountId, in_reply_to: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def quote_post(
        self, ctx: Context, account_id: XAccountId, quoted: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_poll(
        self, ctx: Context, account_id: XAccountId, text: str, poll: XPollSpec, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def edit_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def get_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, fields: XFieldSet | None = None,
    ) -> XPost | None:
        self._not_wired()

    async def get_posts(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XPostRef],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XPost, ...]:
        self._not_wired()

    async def get_poll(self, ctx: Context, account_id: XAccountId, post_ref: XPostRef) -> XPollInfo | None:
        self._not_wired()

    async def hide_reply(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, hidden: bool, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def repost(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def undo_repost(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def like(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unlike(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def bookmark(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_bookmark(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def bookmarks(
        self, ctx: Context, account_id: XAccountId, *, folder: XBookmarkFolderRef | None = None,
        opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def bookmark_folders(self, ctx: Context, account_id: XAccountId) -> tuple[XBookmarkFolder, ...]:
        self._not_wired()

    async def create_bookmark_folder(
        self, ctx: Context, account_id: XAccountId, name: str, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def liking_users(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def reposted_by(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def quotes_of(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def reposts_of(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def reposts_of_me(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def user_posts(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def mentions(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def home_timeline(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def liked_posts(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def search_recent(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def search_all(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def count_recent(
        self, ctx: Context, account_id: XAccountId, query: str, *,
        granularity: XCountGranularity = XCountGranularity.HOUR, opts: XReadOptions | None = None,
    ) -> XCounts:
        self._not_wired()

    async def count_all(
        self, ctx: Context, account_id: XAccountId, query: str, *,
        granularity: XCountGranularity = XCountGranularity.DAY, opts: XReadOptions | None = None,
    ) -> XCounts:
        self._not_wired()

    async def post_analytics(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XPostRef], *,
        start: datetime, end: datetime, granularity: XCountGranularity = XCountGranularity.DAY,
    ) -> tuple[XPostAnalytics, ...]:
        self._not_wired()

    async def native_drafts(self, ctx: Context, account_id: XAccountId) -> tuple[XNativeDraft, ...]:
        self._not_wired()

    async def create_native_draft(
        self, ctx: Context, account_id: XAccountId, text: str, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_native_draft(
        self, ctx: Context, account_id: XAccountId, draft: XNativeDraftRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_article_draft(
        self, ctx: Context, account_id: XAccountId, article: XArticleRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def publish_article(
        self, ctx: Context, account_id: XAccountId, article: XArticleRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def upload_media(
        self, ctx: Context, account_id: XAccountId, data: bytes, *, media_type: str,
        category: XMediaCategory,
    ) -> XUploadSession:
        self._not_wired()

    async def media_upload_init(
        self, ctx: Context, account_id: XAccountId, *, total_bytes: int, media_type: str,
        category: XMediaCategory, additional_owners: Sequence[XUserRef] = (),
    ) -> XUploadSession:
        self._not_wired()

    async def media_upload_append(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, segment_index: int, chunk: bytes,
    ) -> None:
        self._not_wired()

    async def media_upload_finalize(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        self._not_wired()

    async def media_upload_status(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        self._not_wired()

    async def set_alt_text(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, alt_text: str,
    ) -> None:
        self._not_wired()

    async def set_media_metadata(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, metadata: XMediaMetadata,
    ) -> None:
        self._not_wired()

    async def add_subtitles(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, subtitles: XMediaRef,
        language: str, display_name: str = "",
    ) -> None:
        self._not_wired()

    async def remove_subtitles(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, language: str,
    ) -> None:
        self._not_wired()

    async def get_media(
        self, ctx: Context, account_id: XAccountId, keys: Sequence[XMediaKey],
    ) -> tuple[XMediaInfo, ...]:
        self._not_wired()

    async def media_analytics(
        self, ctx: Context, account_id: XAccountId, keys: Sequence[XMediaKey], *,
        start: datetime, end: datetime,
    ) -> tuple[Mapping[str, object], ...]:
        self._not_wired()

    async def add_to_media_library(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, name: str, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_from_media_library(
        self, ctx: Context, account_id: XAccountId, key: XMediaKey, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_media_upload_init(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, *,
        total_bytes: int, media_type: str,
    ) -> XUploadSession:
        self._not_wired()

    async def chat_media_upload_append(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, segment_index: int, chunk: bytes,
    ) -> None:
        self._not_wired()

    async def chat_media_upload_finalize(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        self._not_wired()

    async def chat_media_download(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, media_hash_key: str,
    ) -> bytes:
        self._not_wired()

    async def dm_media_download(
        self, ctx: Context, account_id: XAccountId, dm_event: XDmEventRef, media: XMediaRef,
        resource: str,
    ) -> bytes:
        self._not_wired()

    async def me(self, ctx: Context, account_id: XAccountId, *, fields: XFieldSet | None = None) -> XUser:
        self._not_wired()

    async def get_user(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, fields: XFieldSet | None = None,
    ) -> XUser | None:
        self._not_wired()

    async def get_users(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XUserRef],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XUser, ...]:
        self._not_wired()

    async def get_user_by_username(
        self, ctx: Context, account_id: XAccountId, username: str, *, fields: XFieldSet | None = None,
    ) -> XUser | None:
        self._not_wired()

    async def get_users_by_usernames(
        self, ctx: Context, account_id: XAccountId, usernames: Sequence[str],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XUser, ...]:
        self._not_wired()

    async def search_users(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def followers(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def following(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def follow(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unfollow(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def muted(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def mute(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unmute(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def blocked(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def block(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unblock(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def block_dms(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unblock_dms(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def affiliates(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def create_list(
        self, ctx: Context, account_id: XAccountId, spec: XListSpec, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def update_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, spec: XListSpec,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def get_list(self, ctx: Context, account_id: XAccountId, list_ref: XListRef) -> XListInfo | None:
        self._not_wired()

    async def list_members(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def add_list_member(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, user: XUserRef,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_list_member(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, user: XUserRef,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def list_followers(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def list_posts(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def owned_lists(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        self._not_wired()

    async def followed_lists(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        self._not_wired()

    async def list_memberships(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        self._not_wired()

    async def pinned_lists(self, ctx: Context, account_id: XAccountId) -> tuple[XListInfo, ...]:
        self._not_wired()

    async def follow_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unfollow_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def pin_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unpin_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def dm_events(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        self._not_wired()

    async def dm_events_with(
        self, ctx: Context, account_id: XAccountId, participant: XUserRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        self._not_wired()

    async def dm_conversation_events(
        self, ctx: Context, account_id: XAccountId, conversation: XDmConversationRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        self._not_wired()

    async def dm_event(self, ctx: Context, account_id: XAccountId, event: XDmEventRef) -> XDmEvent | None:
        self._not_wired()

    async def send_dm(
        self, ctx: Context, account_id: XAccountId, participant: XUserRef, message: XDmMessage,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def send_dm_to_conversation(
        self, ctx: Context, account_id: XAccountId, conversation: XDmConversationRef,
        message: XDmMessage, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_dm_group(
        self, ctx: Context, account_id: XAccountId, participants: Sequence[XUserRef],
        message: XDmMessage, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_dm(
        self, ctx: Context, account_id: XAccountId, event: XDmEventRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_conversations(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XChatConversationInfo]:
        self._not_wired()

    async def chat_conversation(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> XChatConversationInfo | None:
        self._not_wired()

    async def chat_events(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XChatEvent]:
        self._not_wired()

    async def send_chat_message(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        encrypted: Mapping[str, object], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_chat_messages(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        messages: Sequence[XChatMessageRef], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_chat_group(
        self, ctx: Context, account_id: XAccountId, members: Sequence[XUserRef], title: str,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def add_chat_members(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        members: Sequence[XUserRef], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_chat_members(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        members: Sequence[XUserRef], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def mark_chat_read(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    async def mark_chat_unread(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    async def send_typing_indicator(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    async def mute_chat(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, muted: bool,
    ) -> None:
        self._not_wired()

    async def archive_chat(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, archived: bool,
    ) -> None:
        self._not_wired()

    async def chat_message_requests(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XChatConversationInfo]:
        self._not_wired()

    async def accept_chat_message_request(
        self, ctx: Context, account_id: XAccountId, request: XChatRequestRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_settings(self, ctx: Context, account_id: XAccountId) -> Mapping[str, object]:
        self._not_wired()

    async def update_chat_settings(
        self, ctx: Context, account_id: XAccountId, settings: Mapping[str, object], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_conversation_keys(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> Mapping[str, object]:
        self._not_wired()

    async def add_chat_conversation_keys(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        keys: Mapping[str, object],
    ) -> None:
        self._not_wired()

    async def user_public_keys(
        self, ctx: Context, account_id: XAccountId, users: Sequence[XUserRef],
    ) -> Mapping[XUserRef, tuple[str, ...]]:
        self._not_wired()

    async def add_user_public_key(self, ctx: Context, account_id: XAccountId, public_key: str) -> None:
        self._not_wired()

    async def get_space(self, ctx: Context, account_id: XAccountId, space: XSpaceRef) -> XSpaceInfo | None:
        self._not_wired()

    async def get_spaces(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XSpaceRef],
    ) -> tuple[XSpaceInfo, ...]:
        self._not_wired()

    async def spaces_by_creators(
        self, ctx: Context, account_id: XAccountId, creators: Sequence[XUserRef],
    ) -> tuple[XSpaceInfo, ...]:
        self._not_wired()

    async def search_spaces(
        self, ctx: Context, account_id: XAccountId, query: str, *, state: str = "all",
    ) -> tuple[XSpaceInfo, ...]:
        self._not_wired()

    async def space_posts(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def space_buyers(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def get_community(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef,
    ) -> XCommunityInfo | None:
        self._not_wired()

    async def search_communities(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XCommunityInfo]:
        self._not_wired()

    async def create_note(
        self, ctx: Context, account_id: XAccountId, note: XNoteRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def evaluate_note(
        self, ctx: Context, account_id: XAccountId, post: XPostRef, text: str,
    ) -> Mapping[str, object]:
        self._not_wired()

    async def notes_written(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XNoteInfo]:
        self._not_wired()

    async def posts_eligible_for_notes(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def delete_note(
        self, ctx: Context, account_id: XAccountId, note: XNoteRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def trends(self, ctx: Context, account_id: XAccountId, woeid: XWoeid) -> tuple[XTrend, ...]:
        self._not_wired()

    async def trend_locations(self, ctx: Context, account_id: XAccountId) -> tuple[XTrendLocation, ...]:
        self._not_wired()

    async def personalized_trends(self, ctx: Context, account_id: XAccountId) -> tuple[XTrend, ...]:
        self._not_wired()

    async def search_news(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XNewsStory]:
        self._not_wired()

    async def get_news(self, ctx: Context, account_id: XAccountId, story: XNewsRef) -> XNewsStory | None:
        self._not_wired()

    async def usage(self, ctx: Context, account_id: XAccountId, *, days: int = 30) -> XUsage:
        self._not_wired()

    async def usage_credits(self, ctx: Context, account_id: XAccountId) -> XUsageCredits:
        self._not_wired()

    async def broadcasts(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XBroadcastInfo]:
        self._not_wired()

    async def schedule_broadcast(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def go_live(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def end_broadcast(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def send_broadcast_chat(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, text: str,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def mute_broadcast_chat_user(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, user: XUserRef,
        *, duration: timedelta | None = None, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def bots(self, ctx: Context, account_id: XAccountId) -> tuple[XBotInfo, ...]:
        self._not_wired()

    async def create_bot(
        self, ctx: Context, account_id: XAccountId, handle: str, display_name: str, *,
        org_only: bool = False, effect_id: EffectId,
    ) -> XTokenGrant:
        self._not_wired()

    async def rotate_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> XTokenGrant:
        self._not_wired()

    async def revoke_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> None:
        self._not_wired()

    async def delete_bot(
        self, ctx: Context, account_id: XAccountId, bot: XBotRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    # -- XStreamPort -------------------------------------------------------

    async def stream_rules(self, ctx: Context, account_id: XAccountId) -> tuple[XStreamRule, ...]:
        self._not_wired()

    async def add_stream_rules(
        self, ctx: Context, account_id: XAccountId, rules: Sequence[XStreamRule], *, dry_run: bool = False,
    ) -> XStreamRuleChange:
        self._not_wired()

    async def delete_stream_rules(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XStreamRuleRef], *, dry_run: bool = False,
    ) -> XStreamRuleChange:
        self._not_wired()

    async def stream_rule_counts(self, ctx: Context, account_id: XAccountId) -> Mapping[str, int]:
        self._not_wired()

    async def connect_filtered(
        self, ctx: Context, account_id: XAccountId, *, fields: XFieldSet | None = None,
        backfill_minutes: int = 0, partition: int | None = None,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_sample(
        self, ctx: Context, account_id: XAccountId, *, ten_percent: bool = False,
        fields: XFieldSet | None = None,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_firehose(
        self, ctx: Context, account_id: XAccountId, *, language: str | None = None,
        partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_likes(
        self, ctx: Context, account_id: XAccountId, *, firehose: bool = False, partition: int = 1,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_activity(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def stream_connections(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XStreamConnection, ...]:
        self._not_wired()

    async def terminate_connections(
        self, ctx: Context, account_id: XAccountId, *, refs: Sequence[XStreamConnectionRef] = (),
        endpoint: str | None = None,
    ) -> int:
        self._not_wired()

    async def stream_webhook_links(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookRef, ...]:
        self._not_wired()

    async def link_stream_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def unlink_stream_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> None:
        self._not_wired()
