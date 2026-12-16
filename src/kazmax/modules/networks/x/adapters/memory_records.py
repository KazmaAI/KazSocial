"""The X data and post ledger kept in memory, for development and tests."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta

from kazmax.kernel.context import Context
from kazmax.kernel.ids import TenantId, WorkspaceId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.kernel.base import Adapter, tenantless
from kazmax.modules.networks.x.ports import (
    XAccountId, XAccountRecord, XAccountRecordsPort, XAccountStatus, XActivityEventId, XActivityEventRecord,
    XAppId, XAppRecord, XAuthAttemptId, XAuthAttemptRecord, XAuthAttemptStatus, XAuthKind, XBookmarkRecord,
    XChatConversationId, XChatConversationRecord, XChatMessageRecord, XCommunityNoteRecord, XCommunityRecord,
    XComplianceJobRecord, XContentRecordsPort, XDmConversationId, XDmConversationRecord, XDmEventRecord,
    XDraftId, XDraftRecord, XDraftState, XDraftVersionRecord, XDuplicateMatch, XFollowDirection,
    XFollowSnapshotRecord, XInboxFilter, XInboxItem, XInboxItemId, XInboxStatus, XIntegrationRecordsPort,
    XLikeRecord, XListId, XListMemberRecord, XListRecord, XMediaId, XMediaRecord, XMentionId, XMentionRecord,
    XMentionStatus, XMonitorId, XMonitorMatchRecord, XMonitorRecord, XPollId, XPollRecord, XPost,
    XPostMetricsRecord, XPostRecord, XPostRef, XPostSource, XPublicationId, XPublicationKind,
    XPublicationRecord, XPublicationState, XQuotaEntry, XQuotaEntryId, XQuotaPolicy, XQuotaPort,
    XQuotaReservation, XQuotaStatus, XSkipReason, XSpaceRecord, XStreamRuleId, XStreamRuleRecord, XThreadId,
    XThreadItemRecord, XThreadRecord, XTokenRecord, XTrendsSnapshotRecord, XUsageSnapshotRecord,
    XUserMetricsRecord, XUserRef, XWebhookSubscriptionRecord, XWoeid,
)


class InMemoryXRecords(
    Adapter, XAccountRecordsPort, XContentRecordsPort, XIntegrationRecordsPort, XQuotaPort,
):
    """X records and the post ledger in memory. Stub: every method raises NotWired.

    Dictionaries per tenant, lost on restart; never for production.
    """

    option_id = "x.sim.memory_records"

    # -- XAccountRecordsPort -----------------------------------------------

    @tenantless
    async def route_x_user(self, x_user: XUserRef) -> tuple[TenantId, XAccountId] | None:
        self._not_wired()

    @tenantless
    async def auth_attempt_by_state(self, state_hash: bytes) -> tuple[TenantId, XAuthAttemptRecord] | None:
        self._not_wired()

    async def save_auth_attempt(self, ctx: Context, attempt: XAuthAttemptRecord) -> None:
        self._not_wired()

    async def finish_auth_attempt(
        self, ctx: Context, attempt_id: XAuthAttemptId, status: XAuthAttemptStatus, *,
        account_id: XAccountId | None = None, error_code: str = "",
    ) -> None:
        self._not_wired()

    async def expire_auth_attempts(self, ctx: Context, before: datetime) -> int:
        self._not_wired()

    async def save_app(self, ctx: Context, app: XAppRecord) -> None:
        self._not_wired()

    async def get_app(self, ctx: Context, app_id: XAppId) -> XAppRecord | None:
        self._not_wired()

    async def list_apps(self, ctx: Context) -> tuple[XAppRecord, ...]:
        self._not_wired()

    async def delete_app(self, ctx: Context, app_id: XAppId) -> None:
        self._not_wired()

    async def save_account(self, ctx: Context, account: XAccountRecord) -> None:
        self._not_wired()

    async def get_account(self, ctx: Context, account_id: XAccountId) -> XAccountRecord | None:
        self._not_wired()

    async def account_by_x_user(self, ctx: Context, x_user: XUserRef) -> XAccountRecord | None:
        self._not_wired()

    async def list_accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
        statuses: frozenset[XAccountStatus] = frozenset(),
    ) -> tuple[XAccountRecord, ...]:
        self._not_wired()

    async def set_account_status(
        self, ctx: Context, account_id: XAccountId, status: XAccountStatus, detail: str = "",
    ) -> None:
        self._not_wired()

    async def set_mentions_cursor(self, ctx: Context, account_id: XAccountId, since: XPostRef) -> None:
        self._not_wired()

    async def delete_account(self, ctx: Context, account_id: XAccountId) -> None:
        self._not_wired()

    async def save_token(self, ctx: Context, token: XTokenRecord) -> None:
        self._not_wired()

    async def current_token(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind,
    ) -> XTokenRecord | None:
        self._not_wired()

    async def tokens_expiring(self, ctx: Context, before: datetime) -> tuple[XTokenRecord, ...]:
        self._not_wired()

    async def revoke_tokens(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()

    # -- XContentRecordsPort -----------------------------------------------

    async def save_post(
        self, ctx: Context, account_id: XAccountId, post: XPost, source: XPostSource,
    ) -> XPostRecord:
        self._not_wired()

    async def post_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> XPostRecord | None:
        self._not_wired()

    async def save_publication(self, ctx: Context, publication: XPublicationRecord) -> None:
        self._not_wired()

    async def publication(self, ctx: Context, publication_id: XPublicationId) -> XPublicationRecord | None:
        self._not_wired()

    async def publication_by_post(
        self, ctx: Context, account_id: XAccountId, post: XPostRef,
    ) -> XPublicationRecord | None:
        self._not_wired()

    async def publications(
        self, ctx: Context, account_id: XAccountId, page: PageRequest, *,
        states: frozenset[XPublicationState] = frozenset(),
        kinds: frozenset[XPublicationKind] = frozenset(),
    ) -> PageOf[XPublicationRecord]:
        self._not_wired()

    async def set_publication_state(
        self, ctx: Context, publication_id: XPublicationId, state: XPublicationState, *,
        post: XPostRef | None = None, detail: str = "",
    ) -> None:
        self._not_wired()

    async def save_draft(self, ctx: Context, draft: XDraftRecord) -> None:
        self._not_wired()

    async def draft(self, ctx: Context, draft_id: XDraftId) -> XDraftRecord | None:
        self._not_wired()

    async def drafts(
        self, ctx: Context, account_id: XAccountId, page: PageRequest, *,
        states: frozenset[XDraftState] = frozenset(),
    ) -> PageOf[XDraftRecord]:
        self._not_wired()

    async def save_draft_version(self, ctx: Context, version: XDraftVersionRecord) -> None:
        self._not_wired()

    async def draft_versions(self, ctx: Context, draft_id: XDraftId) -> tuple[XDraftVersionRecord, ...]:
        self._not_wired()

    async def save_thread(self, ctx: Context, thread: XThreadRecord) -> None:
        self._not_wired()

    async def thread(self, ctx: Context, thread_id: XThreadId) -> XThreadRecord | None:
        self._not_wired()

    async def save_thread_item(self, ctx: Context, item: XThreadItemRecord) -> None:
        self._not_wired()

    async def thread_items(self, ctx: Context, thread_id: XThreadId) -> tuple[XThreadItemRecord, ...]:
        self._not_wired()

    async def save_media(self, ctx: Context, media: XMediaRecord) -> None:
        self._not_wired()

    async def media(self, ctx: Context, media_id: XMediaId) -> XMediaRecord | None:
        self._not_wired()

    async def save_poll(self, ctx: Context, poll: XPollRecord) -> None:
        self._not_wired()

    async def poll(self, ctx: Context, poll_id: XPollId) -> XPollRecord | None:
        self._not_wired()

    async def save_mention(self, ctx: Context, mention: XMentionRecord) -> bool:
        self._not_wired()

    async def mention(self, ctx: Context, mention_id: XMentionId) -> XMentionRecord | None:
        self._not_wired()

    async def mentions(
        self, ctx: Context, account_id: XAccountId, page: PageRequest, *,
        statuses: frozenset[XMentionStatus] = frozenset(),
    ) -> PageOf[XMentionRecord]:
        self._not_wired()

    async def set_mention_status(
        self, ctx: Context, mention_id: XMentionId, status: XMentionStatus, *,
        skip_reason: XSkipReason | None = None, draft_id: XDraftId | None = None,
        publication_id: XPublicationId | None = None,
    ) -> None:
        self._not_wired()

    async def save_dm_conversation(self, ctx: Context, conversation: XDmConversationRecord) -> None:
        self._not_wired()

    async def dm_conversation(
        self, ctx: Context, conversation_id: XDmConversationId,
    ) -> XDmConversationRecord | None:
        self._not_wired()

    async def save_dm_event(self, ctx: Context, event: XDmEventRecord) -> bool:
        self._not_wired()

    async def dm_event_records(
        self, ctx: Context, conversation_id: XDmConversationId, page: PageRequest,
    ) -> PageOf[XDmEventRecord]:
        self._not_wired()

    async def save_chat_conversation(self, ctx: Context, conversation: XChatConversationRecord) -> None:
        self._not_wired()

    async def chat_conversation_record(
        self, ctx: Context, conversation_id: XChatConversationId,
    ) -> XChatConversationRecord | None:
        self._not_wired()

    async def save_chat_message(self, ctx: Context, message: XChatMessageRecord) -> bool:
        self._not_wired()

    async def chat_message_records(
        self, ctx: Context, conversation_id: XChatConversationId, page: PageRequest,
    ) -> PageOf[XChatMessageRecord]:
        self._not_wired()

    async def save_list(self, ctx: Context, record: XListRecord) -> None:
        self._not_wired()

    async def list_records(self, ctx: Context, account_id: XAccountId) -> tuple[XListRecord, ...]:
        self._not_wired()

    async def save_list_member(self, ctx: Context, member: XListMemberRecord) -> None:
        self._not_wired()

    async def list_member_records(self, ctx: Context, list_id: XListId) -> tuple[XListMemberRecord, ...]:
        self._not_wired()

    async def save_space(self, ctx: Context, space: XSpaceRecord) -> None:
        self._not_wired()

    async def space_records(self, ctx: Context, account_id: XAccountId) -> tuple[XSpaceRecord, ...]:
        self._not_wired()

    async def save_community(self, ctx: Context, community: XCommunityRecord) -> None:
        self._not_wired()

    async def community_records(self, ctx: Context, account_id: XAccountId) -> tuple[XCommunityRecord, ...]:
        self._not_wired()

    async def save_bookmark(self, ctx: Context, bookmark: XBookmarkRecord) -> None:
        self._not_wired()

    async def delete_bookmark_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> None:
        self._not_wired()

    async def save_like(self, ctx: Context, like: XLikeRecord) -> None:
        self._not_wired()

    async def delete_like_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> None:
        self._not_wired()

    async def save_monitor(self, ctx: Context, monitor: XMonitorRecord) -> None:
        self._not_wired()

    async def monitor(self, ctx: Context, monitor_id: XMonitorId) -> XMonitorRecord | None:
        self._not_wired()

    async def monitors(
        self, ctx: Context, workspace_id: WorkspaceId | None = None, *, active_only: bool = True,
    ) -> tuple[XMonitorRecord, ...]:
        self._not_wired()

    async def delete_monitor(self, ctx: Context, monitor_id: XMonitorId) -> None:
        self._not_wired()

    async def save_monitor_match(self, ctx: Context, match: XMonitorMatchRecord) -> bool:
        self._not_wired()

    async def monitor_matches(
        self, ctx: Context, monitor_id: XMonitorId, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XMonitorMatchRecord]:
        self._not_wired()

    async def save_follow_snapshot(self, ctx: Context, snapshot: XFollowSnapshotRecord) -> None:
        self._not_wired()

    async def follow_snapshots(
        self, ctx: Context, account_id: XAccountId, direction: XFollowDirection, page: PageRequest,
    ) -> PageOf[XFollowSnapshotRecord]:
        self._not_wired()

    async def save_post_metrics(self, ctx: Context, metrics: XPostMetricsRecord) -> None:
        self._not_wired()

    async def post_metrics(
        self, ctx: Context, account_id: XAccountId, post: XPostRef,
    ) -> tuple[XPostMetricsRecord, ...]:
        self._not_wired()

    async def save_user_metrics(self, ctx: Context, metrics: XUserMetricsRecord) -> None:
        self._not_wired()

    async def user_metrics(
        self, ctx: Context, x_user: XUserRef, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XUserMetricsRecord]:
        self._not_wired()

    async def save_trends_snapshot(self, ctx: Context, snapshot: XTrendsSnapshotRecord) -> None:
        self._not_wired()

    async def trends_snapshots(
        self, ctx: Context, page: PageRequest, *, woeid: XWoeid | None = None, since: datetime | None = None,
    ) -> PageOf[XTrendsSnapshotRecord]:
        self._not_wired()

    async def save_community_note(self, ctx: Context, note: XCommunityNoteRecord) -> None:
        self._not_wired()

    async def community_notes(
        self, ctx: Context, account_id: XAccountId, *, on_own_posts: bool | None = None,
    ) -> tuple[XCommunityNoteRecord, ...]:
        self._not_wired()

    async def save_inbox_item(self, ctx: Context, item: XInboxItem) -> None:
        self._not_wired()

    async def inbox_item(self, ctx: Context, item_id: XInboxItemId) -> XInboxItem | None:
        self._not_wired()

    async def inbox_items(
        self, ctx: Context, workspace_id: WorkspaceId, filters: XInboxFilter, page: PageRequest,
    ) -> PageOf[XInboxItem]:
        self._not_wired()

    async def inbox_counts(self, ctx: Context, workspace_id: WorkspaceId) -> Mapping[XInboxStatus, int]:
        self._not_wired()

    async def erase_post_everywhere(self, ctx: Context, post: XPostRef) -> int:
        self._not_wired()

    async def erase_x_user_everywhere(self, ctx: Context, x_user: XUserRef) -> int:
        self._not_wired()

    # -- XIntegrationRecordsPort -------------------------------------------

    async def save_stream_rule(self, ctx: Context, rule: XStreamRuleRecord) -> None:
        self._not_wired()

    async def stream_rule_records(self, ctx: Context, app_id: XAppId) -> tuple[XStreamRuleRecord, ...]:
        self._not_wired()

    async def delete_stream_rule_record(self, ctx: Context, rule_id: XStreamRuleId) -> None:
        self._not_wired()

    async def save_webhook_subscription(
        self, ctx: Context, subscription: XWebhookSubscriptionRecord,
    ) -> None:
        self._not_wired()

    async def webhook_subscriptions(
        self, ctx: Context, app_id: XAppId | None = None,
    ) -> tuple[XWebhookSubscriptionRecord, ...]:
        self._not_wired()

    async def save_activity_event(self, ctx: Context, event: XActivityEventRecord) -> bool:
        self._not_wired()

    async def unprocessed_activity_events(
        self, ctx: Context, *, limit: int = 100,
    ) -> tuple[XActivityEventRecord, ...]:
        self._not_wired()

    async def mark_activity_event_processed(self, ctx: Context, event_id: XActivityEventId) -> None:
        self._not_wired()

    async def save_usage_snapshot(self, ctx: Context, snapshot: XUsageSnapshotRecord) -> None:
        self._not_wired()

    async def usage_snapshots(
        self, ctx: Context, app_id: XAppId, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XUsageSnapshotRecord]:
        self._not_wired()

    async def save_compliance_job(self, ctx: Context, job: XComplianceJobRecord) -> None:
        self._not_wired()

    async def compliance_job_records(
        self, ctx: Context, page: PageRequest, *, unapplied_only: bool = False,
    ) -> PageOf[XComplianceJobRecord]:
        self._not_wired()

    # -- XQuotaPort --------------------------------------------------------

    async def reserve(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, text: str, *, at: datetime,
    ) -> XQuotaReservation:
        self._not_wired()

    async def confirm(
        self, ctx: Context, reservation_id: XQuotaEntryId, post: XPostRef,
        publication_id: XPublicationId | None = None,
    ) -> None:
        self._not_wired()

    async def release(self, ctx: Context, reservation_id: XQuotaEntryId, reason: str) -> None:
        self._not_wired()

    async def record_external(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, post: XPostRef, text: str,
        *, at: datetime,
    ) -> None:
        self._not_wired()

    async def mark_post_deleted(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> bool:
        self._not_wired()

    async def count_since(
        self, ctx: Context, account_id: XAccountId, since: datetime,
        kinds: frozenset[XPublicationKind] = frozenset(),
    ) -> int:
        self._not_wired()

    async def find_duplicate(
        self, ctx: Context, account_id: XAccountId, text: str, window: timedelta,
    ) -> XDuplicateMatch | None:
        self._not_wired()

    async def quota_status(self, ctx: Context, account_id: XAccountId) -> XQuotaStatus:
        self._not_wired()

    async def set_quota_policy(self, ctx: Context, account_id: XAccountId, policy: XQuotaPolicy) -> None:
        self._not_wired()

    async def quota_history(
        self, ctx: Context, account_id: XAccountId, page: PageRequest,
    ) -> PageOf[XQuotaEntry]:
        self._not_wired()

    async def record_read(
        self, ctx: Context, account_id: XAccountId, operation_id: str, units: int,
    ) -> None:
        self._not_wired()

    async def reads_since(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        self._not_wired()
