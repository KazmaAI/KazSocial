"""A fake X for development and tests: no network, no X account, no cost."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAccountStatus, XActivityEventKind, XActivitySubscription, XActivitySubscriptionRef, XApiPlan,
    XApiPort, XApiResponse, XAppId, XArticleRef, XArticleRequest, XAuthCallback, XAuthKind,
    XAuthorizationStart, XAuthPort, XBookmarkFolder, XBookmarkFolderRef, XBotInfo, XBotRef, XBroadcastInfo,
    XBroadcastRef, XBroadcastRequest, XCapability, XCapabilityPort, XCapabilityReport, XCapabilityState,
    XChatConversationInfo, XChatConversationRef, XChatCryptoPort, XChatEvent, XChatMessage, XChatMessageRef,
    XChatRequestRef, XCommunityInfo, XCommunityRef, XComplianceJobInfo, XComplianceJobRef,
    XComplianceJobStatus, XComplianceKind, XCompliancePort, XComplianceResult, XCountGranularity, XCounts,
    XDeveloperAccount, XDmConversationRef, XDmEvent, XDmEventRef, XDmMessage, XFieldSet, XListInfo, XListRef,
    XListSpec, XMediaCategory, XMediaInfo, XMediaKey, XMediaMetadata, XMediaRef, XNativeDraft,
    XNativeDraftRef, XNewsRef, XNewsStory, XNoteInfo, XNoteRef, XNoteRequest, XPage, XPollInfo, XPollSpec,
    XPost, XPostAnalytics, XPostRef, XPostRequest, XReadOptions, XReferencedPost, XSecretRef,
    XSimFault, XSimulatorPort,
    XSpaceInfo, XSpaceRef, XStreamConnection, XStreamConnectionRef, XStreamEvent, XStreamPort, XStreamRule,
    XStreamRuleChange, XStreamRuleRef, XTokenGrant, XTrend, XTrendLocation, XUploadSession, XUsage,
    XUsageCredits, XUser, XUserRef, XWebhookEvent, XWebhookInfo, XWebhookPort, XWebhookRef, XWoeid,
)


class FakeX(
    Adapter, XApiPort, XAuthPort, XStreamPort, XWebhookPort, XCompliancePort, XCapabilityPort,
    XChatCryptoPort, XSimulatorPort,
):
    """A fake X in memory. Stub: every method raises NotWired.

    It follows X API v2's shapes, limits and errors, including a timeout after a
    post was made, so the unknown-outcome path can be tested end to end.
    """

    option_id = "x.sim.fake_x"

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
        return _reply(self, account_id, in_reply_to, post, effect_id)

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
        del ctx, account_id, fields
        return _box(self)["posts"].get(str(post_ref))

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
        del ctx, user
        return _page(self, account_id, "mentions", opts)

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
        del ctx
        since = None if opts is None or opts.since_id is None else str(opts.since_id)
        events = [
            event for event in _box(self)["dms"].get(str(account_id), [])
            if since is None or str(event.id) > since
        ]
        return XPage(items=tuple(events))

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
        del ctx, participant
        box = _box(self)
        event = XDmEvent(
            id=XDmEventRef(_next_id(box, "d")), kind="MessageCreate", text=message.text,
            created_at=datetime.now(timezone.utc),
        )
        box["dms"].setdefault(str(account_id), []).append(event)
        return EffectResult(Outcome.DONE, effect_id, external_id=str(event.id))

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

    # -- XAuthPort ---------------------------------------------------------

    @tenantless
    async def parse_callback(self, query: Mapping[str, str]) -> XAuthCallback:
        self._not_wired()

    @tenantless
    async def attempt_tenant(self, state: str) -> TenantId | None:
        self._not_wired()

    async def oauth1_request_token(
        self, ctx: Context, app_id: XAppId, callback_url: str,
    ) -> XAuthorizationStart:
        self._not_wired()

    async def oauth1_access_token(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        self._not_wired()

    async def oauth1_sign(
        self, ctx: Context, account_id: XAccountId, method: str, url: str, params: Mapping[str, str],
    ) -> str:
        self._not_wired()

    async def oauth2_authorize(
        self, ctx: Context, app_id: XAppId, redirect_uri: str, scopes: frozenset[str],
    ) -> XAuthorizationStart:
        self._not_wired()

    async def oauth2_exchange(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        self._not_wired()

    async def oauth2_refresh(self, ctx: Context, account_id: XAccountId) -> XTokenGrant:
        self._not_wired()

    async def oauth2_revoke(self, ctx: Context, account_id: XAccountId) -> None:
        self._not_wired()

    async def app_bearer(self, ctx: Context, app_id: XAppId) -> XSecretRef:
        self._not_wired()

    async def app_bearer_invalidate(self, ctx: Context, app_id: XAppId) -> None:
        self._not_wired()

    async def authorization_header(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind, method: str, url: str,
        params: Mapping[str, str],
    ) -> str:
        self._not_wired()

    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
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

    # -- XWebhookPort ------------------------------------------------------

    @tenantless
    async def answer_crc(self, app_id: XAppId, crc_token: str) -> str:
        self._not_wired()

    @tenantless
    async def verify_signature(self, app_id: XAppId, headers: Mapping[str, str], body: bytes) -> bool:
        self._not_wired()

    @tenantless
    async def parse_events(
        self, app_id: XAppId, headers: Mapping[str, str], body: bytes,
    ) -> tuple[XWebhookEvent, ...]:
        self._not_wired()

    async def register_webhook(self, ctx: Context, account_id: XAccountId, url: str) -> XWebhookInfo:
        self._not_wired()

    async def webhooks(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookInfo, ...]:
        self._not_wired()

    async def revalidate_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> bool:
        self._not_wired()

    async def delete_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def replay_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, start: datetime, end: datetime,
    ) -> str:
        self._not_wired()

    async def subscribe_account(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def account_subscribed(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> bool:
        self._not_wired()

    async def subscribed_accounts(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> tuple[XUserRef, ...]:
        self._not_wired()

    async def subscription_count(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()

    async def unsubscribe_account(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, user: XUserRef,
    ) -> None:
        self._not_wired()

    async def activity_subscriptions(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XActivitySubscription, ...]:
        self._not_wired()

    async def create_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def update_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def delete_activity_subscriptions(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XActivitySubscriptionRef],
    ) -> None:
        self._not_wired()

    # -- XCompliancePort ---------------------------------------------------

    async def create_compliance_job(
        self, ctx: Context, account_id: XAccountId, kind: XComplianceKind, *, name: str = "",
        resumable: bool = False,
    ) -> XComplianceJobInfo:
        self._not_wired()

    async def upload_compliance_ids(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobInfo, ids: Sequence[str],
    ) -> None:
        self._not_wired()

    async def compliance_job(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobRef,
    ) -> XComplianceJobInfo:
        self._not_wired()

    async def compliance_jobs(
        self, ctx: Context, account_id: XAccountId, kind: XComplianceKind, *,
        status: XComplianceJobStatus | None = None,
    ) -> tuple[XComplianceJobInfo, ...]:
        self._not_wired()

    async def cancel_compliance_job(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobRef,
    ) -> None:
        self._not_wired()

    async def compliance_results(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobInfo,
    ) -> tuple[XComplianceResult, ...]:
        self._not_wired()

    async def connect_posts_compliance(
        self, ctx: Context, account_id: XAccountId, *, partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    async def connect_users_compliance(
        self, ctx: Context, account_id: XAccountId, *, partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    async def connect_likes_compliance(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    async def connect_labels(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        self._not_wired()

    # -- XCapabilityPort ---------------------------------------------------

    async def probe(self, ctx: Context, account_id: XAccountId) -> XCapabilityReport:
        self._not_wired()

    async def probe_operation(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
    ) -> XCapabilityState:
        self._not_wired()

    async def capability_report(
        self, ctx: Context, account_id: XAccountId,
    ) -> XCapabilityReport | None:
        self._not_wired()

    async def allows(
        self, ctx: Context, account_id: XAccountId, capability: XCapability,
    ) -> XCapabilityState:
        self._not_wired()

    async def declare_plan(self, ctx: Context, app_id: XAppId, plan: XApiPlan) -> None:
        self._not_wired()

    async def api_plan(self, ctx: Context, app_id: XAppId) -> XApiPlan:
        self._not_wired()

    async def max_post_length(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()

    # -- XChatCryptoPort ---------------------------------------------------

    async def ensure_identity_key(self, ctx: Context, account_id: XAccountId) -> str:
        self._not_wired()

    async def encrypt_message(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        message: XChatMessage,
    ) -> Mapping[str, object]:
        self._not_wired()

    async def decrypt_event(
        self, ctx: Context, account_id: XAccountId, event: XChatEvent,
    ) -> XChatEvent:
        self._not_wired()

    async def rotate_conversation_key(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    # -- XSimulatorPort ----------------------------------------------------

    async def sim_seed_account(
        self, ctx: Context, username: str, *, plan: XApiPlan = XApiPlan.BASIC,
    ) -> XUser:
        del ctx, plan
        box = _box(self)
        user = XUser(id=XUserRef(_next_id(box, "u")), username=username, name=username)
        box["users"][str(user.id)] = user
        box["owner"] = user
        return user

    async def sim_inject_mention(
        self, ctx: Context, account_id: XAccountId, author: str, text: str, *,
        in_reply_to: XPostRef | None = None,
    ) -> XPost:
        del ctx
        return _inject_post(self, account_id, author, text, in_reply_to, into="mentions")

    async def sim_inject_post(self, ctx: Context, author: str, text: str) -> XPost:
        del ctx
        return _inject_post(self, None, author, text, None, into=None)

    async def sim_inject_dm(self, ctx: Context, account_id: XAccountId, sender: str, text: str) -> XDmEvent:
        del ctx
        box = _box(self)
        author = _user(box, sender)
        event = XDmEvent(
            id=XDmEventRef(_next_id(box, "d")), kind="MessageCreate",
            sender=author.id, text=text, created_at=datetime.now(timezone.utc),
            raw={"handle": sender},
        )
        box["dms"].setdefault(str(account_id), []).append(event)
        box["handles"][str(author.id)] = sender
        return event

    async def sim_inject_chat_message(
        self, ctx: Context, account_id: XAccountId, sender: str, text: str,
    ) -> XChatEvent:
        self._not_wired()

    async def sim_inject_activity(
        self, ctx: Context, account_id: XAccountId, kind: XActivityEventKind,
        payload: Mapping[str, object],
    ) -> XWebhookEvent:
        self._not_wired()

    async def sim_delete_on_x(self, ctx: Context, post: XPostRef) -> None:
        self._not_wired()

    async def sim_set_account_status(self, ctx: Context, x_user: XUserRef, status: XAccountStatus) -> None:
        self._not_wired()

    async def sim_set_plan(self, ctx: Context, plan: XApiPlan) -> None:
        self._not_wired()

    async def sim_set_rate_limit(
        self, ctx: Context, operation_id: str, *, limit: int, remaining: int, reset_in: timedelta,
    ) -> None:
        self._not_wired()

    async def sim_fail_next(
        self, ctx: Context, operation_id: str, fault: XSimFault, *, times: int = 1,
    ) -> None:
        del ctx
        _box(self)["faults"].setdefault(operation_id, []).extend([fault] * times)

    async def sim_advance_clock(self, ctx: Context, by: timedelta) -> None:
        self._not_wired()

    async def sim_published(self, ctx: Context, account_id: XAccountId) -> tuple[XPost, ...]:
        del ctx
        box = _box(self)
        return tuple(box["posts"][item] for item in box["published"].get(str(account_id), []))

    async def sim_reset(self, ctx: Context) -> None:
        self._not_wired()

    async def sim_load_cassette(self, ctx: Context, name: str) -> None:
        self._not_wired()

    async def sim_save_cassette(self, ctx: Context, name: str) -> None:
        self._not_wired()


def _box(adapter: FakeX) -> dict:
    """The simulator's memory. It is not a secret and it is not a child process."""
    box = getattr(adapter, "_sim", None)
    if box is None:
        box = {
            "n": 0, "users": {}, "posts": {}, "mentions": {}, "dms": {}, "published": {},
            "faults": {}, "handles": {}, "owner": None,
        }
        adapter._sim = box
    return box


def _next_id(box: dict, prefix: str) -> str:
    box["n"] += 1
    return f"{prefix}{box['n']:04d}"


def _user(box: dict, username: str) -> XUser:
    for user in box["users"].values():
        if user.username == username:
            return user
    user = XUser(id=XUserRef(_next_id(box, "u")), username=username, name=username)
    box["users"][str(user.id)] = user
    box["handles"][str(user.id)] = username
    return user


def _inject_post(adapter, account_id, author: str, text: str, in_reply_to, *, into: str | None) -> XPost:
    box = _box(adapter)
    user = _user(box, author)
    referenced = () if in_reply_to is None else (XReferencedPost(kind="replied_to", post=in_reply_to),)
    post = XPost(
        id=XPostRef(_next_id(box, "p")), text=text, author=user.id,
        created_at=datetime.now(timezone.utc), referenced=referenced, raw={"handle": author},
    )
    box["posts"][str(post.id)] = post
    if into is not None and account_id is not None:
        box[into].setdefault(str(account_id), []).append(str(post.id))
    return post


def _page(adapter, account_id, kind: str, opts) -> XPage:
    box = _box(adapter)
    since = None if opts is None or opts.since_id is None else str(opts.since_id)
    posts = []
    for post_id in box[kind].get(str(account_id), []):
        if since is None or post_id > since:
            posts.append(box["posts"][post_id])
    return XPage(items=tuple(posts))


def _reply(adapter, account_id, in_reply_to, post: XPostRequest, effect_id) -> EffectResult:
    box = _box(adapter)
    fault = None
    waiting = box["faults"].get("reply")
    if waiting:
        fault = waiting.pop(0)
    if fault is XSimFault.TIMEOUT_BEFORE_SEND:
        return EffectResult(
            Outcome.REFUSED, effect_id, detail="The simulator refused before sending. رُفض قبل الإرسال.",
        )
    made = XPost(
        id=XPostRef(_next_id(box, "p")), text=post.text, author=None,
        created_at=datetime.now(timezone.utc),
        referenced=(XReferencedPost(kind="replied_to", post=in_reply_to),),
    )
    box["posts"][str(made.id)] = made
    box["published"].setdefault(str(account_id), []).append(str(made.id))
    if fault is XSimFault.TIMEOUT_AFTER_SEND:
        return EffectResult(
            Outcome.UNKNOWN, effect_id, external_id=str(made.id),
            detail="The simulator timed out after sending. انتهت المهلة بعد الإرسال.",
        )
    return EffectResult(Outcome.DONE, effect_id, external_id=str(made.id))
