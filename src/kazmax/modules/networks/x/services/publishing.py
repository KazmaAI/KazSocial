"""The one service that publishes to X, and owns what it publishes."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.governor.ports import ApprovalStore, KillSwitchPort
from kazmax.modules.behaviour.ports import BehaviourStorePort
from kazmax.modules.effects.ports import EffectId, EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.scheduling.ports import ScheduleStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XAccountRecordsPort, XApiPort, XArticleRequest, XBackoff, XCapabilityPort, XCapabilityState,
    XCommunityRef, XContentRecordsPort, XDraftId, XDuplicateMatch, XMediaId, XPolicyDecision, XPollSpec,
    XPostPreview, XPostRef, XPostRequest, XPreparedPublication, XPublicationId, XPublicationKind,
    XPublicationRecord, XPublicationState, XQuotaPort, XQuotaStatus, XRateLimitPort, XTextLength, XThreadId,
    XThreadNumbering, XThreadPlan,
)


class XPublishingService:
    """Publishes posts, replies, quotes, threads, polls and articles.

    Before anything is sent it checks the stop-all switch, the policies, the plan, the
    quota, the rate limit and the duplicate guard. Each post is written to the effect
    journal before and after it is sent. Only what it published may be edited or
    deleted, and an unknown outcome is checked on X, never retried blindly.
    """

    def __init__(
        self, api: XApiPort, quota: XQuotaPort, rate_limits: XRateLimitPort, capabilities: XCapabilityPort,
        records: XContentRecordsPort, accounts: XAccountRecordsPort, journal: EffectJournalPort,
        kill_switches: KillSwitchPort, approvals: ApprovalStore, behaviour: BehaviourStorePort,
        schedules: ScheduleStorePort, outbox: OutboxPort,
    ) -> None:
        self._api = api
        self._quota = quota
        self._rate_limits = rate_limits
        self._capabilities = capabilities
        self._records = records
        self._accounts = accounts
        self._journal = journal
        self._kill_switches = kill_switches
        self._approvals = approvals
        self._behaviour = behaviour
        self._schedules = schedules
        self._outbox = outbox

    async def publish_post(
        self, ctx: Context, account_id: XAccountId, post: XPostRequest, *, draft_id: XDraftId | None = None,
    ) -> EffectResult:
        """Publish a post after every check, through the effect journal."""
        not_wired("x.workflow.publish.post")

    async def publish_reply(
        self, ctx: Context, account_id: XAccountId, in_reply_to: XPostRef, post: XPostRequest, *,
        draft_id: XDraftId | None = None,
    ) -> EffectResult:
        """Publish a reply."""
        not_wired("x.workflow.publish.reply")

    async def publish_quote(
        self, ctx: Context, account_id: XAccountId, quoted: XPostRef, post: XPostRequest, *,
        draft_id: XDraftId | None = None,
    ) -> EffectResult:
        """Publish a quote of a post."""
        not_wired("x.workflow.publish.quote")

    async def publish_thread(self, ctx: Context, thread_id: XThreadId) -> tuple[EffectResult, ...]:
        """Publish a thread item by item, each a reply to the one before."""
        not_wired("x.workflow.publish.thread")

    async def resume_thread(self, ctx: Context, thread_id: XThreadId) -> tuple[EffectResult, ...]:
        """Continue a thread once its last item has been checked on X."""
        not_wired("x.workflow.publish.thread_resume")

    async def publish_poll(
        self, ctx: Context, account_id: XAccountId, text: str, poll: XPollSpec, *,
        draft_id: XDraftId | None = None,
    ) -> EffectResult:
        """Publish a poll."""
        not_wired("x.workflow.publish.poll")

    async def publish_to_community(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef, post: XPostRequest,
    ) -> EffectResult:
        """Publish a post inside a Community."""
        not_wired("x.workflow.publish.community")

    async def publish_article(
        self, ctx: Context, account_id: XAccountId, article: XArticleRequest,
    ) -> EffectResult:
        """Create and publish an X article."""
        not_wired("x.workflow.publish.article")

    async def publish_draft(self, ctx: Context, draft_id: XDraftId) -> EffectResult:
        """Publish the approved version of a draft."""
        not_wired("x.workflow.publish.draft")

    async def publish_scheduled(self, ctx: Context, draft_id: XDraftId, slot_id: UUID) -> EffectResult:
        """Called by the scheduler under the draft's organisation; same checks as any post."""
        not_wired("x.workflow.publish.scheduled")

    async def edit_post(
        self, ctx: Context, publication_id: XPublicationId, post: XPostRequest,
    ) -> EffectResult:
        """Edit a post KazmaX published, inside X's edit window."""
        not_wired("x.workflow.publish.edit")

    async def delete_post(self, ctx: Context, publication_id: XPublicationId) -> EffectResult:
        """Delete a post KazmaX published. It cannot be undone."""
        not_wired("x.workflow.publish.delete")

    async def check_length(self, ctx: Context, account_id: XAccountId, text: str) -> XTextLength:
        """X's weighted count: a link counts 23 (t.co), most CJK characters and emoji count 2."""
        not_wired("x.workflow.publish.length_check")

    async def split_thread(
        self, ctx: Context, account_id: XAccountId, text: str, *,
        numbering: XThreadNumbering = XThreadNumbering.NONE,
    ) -> XThreadPlan:
        """Split at sentence ends so every item fits the weighted limit."""
        not_wired("x.workflow.publish.thread_split")

    async def check_duplicate(
        self, ctx: Context, account_id: XAccountId, text: str,
    ) -> XDuplicateMatch | None:
        """An earlier post with the same folded text inside the policy's window."""
        not_wired("x.workflow.publish.duplicate_guard")

    async def check_kill_switch(self, ctx: Context, account_id: XAccountId) -> None:
        """Raise KillSwitchEngaged when posting is stopped for the account or its workspace."""
        not_wired("x.workflow.publish.kill_switch_check")

    async def check_quota(self, ctx: Context, account_id: XAccountId, kind: XPublicationKind) -> XQuotaStatus:
        """Raise QuotaExceeded when the post ledger has no slot left."""
        not_wired("x.workflow.publish.quota_check")

    async def check_ownership(
        self, ctx: Context, account_id: XAccountId, post: XPostRef,
    ) -> XPublicationRecord:
        """The publication behind a post, or a refusal: nothing else is edited or deleted."""
        not_wired("x.workflow.publish.ownership")

    async def check_media(self, ctx: Context, account_id: XAccountId, media: Sequence[XMediaId]) -> None:
        """Refuse media without alt text, not yet processed, expired or not allowed by the plan."""
        not_wired("x.workflow.publish.media_check")

    async def check_capability(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind,
    ) -> XCapabilityState:
        """Whether the account's plan allows this kind of post."""
        not_wired("x.workflow.publish.capability_check")

    async def check_policy(self, ctx: Context, account_id: XAccountId, post: XPostRequest) -> XPolicyDecision:
        """The organisation's posting policy and X's automation rules."""
        not_wired("x.workflow.publish.policy_check")

    async def check_rate_limit(self, ctx: Context, account_id: XAccountId, operation_id: str) -> XBackoff:
        """Whether X's limit allows the call now, or how long to wait."""
        not_wired("x.workflow.publish.rate_limit_check")

    async def apply_disclosures(
        self, ctx: Context, account_id: XAccountId, post: XPostRequest,
    ) -> XPostRequest:
        """Set the labels the policy requires on the post."""
        not_wired("x.workflow.publish.disclosure")

    async def prepare(
        self, ctx: Context, account_id: XAccountId, post: XPostRequest, kind: XPublicationKind,
    ) -> XPreparedPublication:
        """Every check, and a quota reservation; nothing is sent."""
        not_wired("x.workflow.publish.prepare")

    async def record_intent(self, ctx: Context, prepared: XPreparedPublication) -> EffectId:
        """Write the intent to the effect journal; the effect id goes with the request."""
        not_wired("x.workflow.publish.effect_journal")

    async def reconcile(self, ctx: Context, publication_id: XPublicationId) -> XPublicationState:
        """Look for the post on X: published, or absent and safe to try again."""
        not_wired("x.workflow.publish.reconcile")

    async def reconcile_pending(self, ctx: Context) -> int:
        """Reconcile every publication whose outcome is unknown."""
        not_wired("x.workflow.publish.reconcile_sweep")

    async def preview(self, ctx: Context, account_id: XAccountId, post: XPostRequest) -> XPostPreview:
        """How the post will look, with its length and warnings."""
        not_wired("x.workflow.publish.preview")

    async def publication(self, ctx: Context, publication_id: XPublicationId) -> XPublicationRecord:
        """One publication."""
        not_wired("x.workflow.publish.get")

    async def publications(
        self, ctx: Context, account_id: XAccountId, page: PageRequest, *,
        states: frozenset[XPublicationState] = frozenset(),
    ) -> PageOf[XPublicationRecord]:
        """Publications, newest first."""
        not_wired("x.workflow.publish.list")
