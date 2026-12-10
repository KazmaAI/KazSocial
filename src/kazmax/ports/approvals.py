"""Approvals: who must agree before KazmaX acts, and the stop-all switch.

Nobody posts alone on an official account (docs/02-new-requirements.md,
section 2). A policy matches an action (a post, a reply, a DM, a delete...)
on an account at a risk level and says who approves it: nobody (automatic),
one person, N of M, or a chain of steps. A decision is taken once, from the
decider's own channel, and the person who asked never approves their own
request.

The stop-all switch (:class:`KillSwitchPort`) is checked before every outward
action (docs/06-architecture.md, rule 4).
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.ids import MemberId, WorkspaceId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.kernel.base import Port, tenantless

ApprovalPolicyId = NewType("ApprovalPolicyId", UUID)
ApprovalRequestId = NewType("ApprovalRequestId", UUID)
ApprovalDecisionId = NewType("ApprovalDecisionId", UUID)
DelegationId = NewType("DelegationId", UUID)
KillSwitchId = NewType("KillSwitchId", UUID)
CommentId = NewType("CommentId", UUID)


class ActionType(StrEnum):
    """What a policy can ask approval for. Policies key on the string, so more may follow."""

    POST = "post"
    REPLY = "reply"
    QUOTE = "quote"
    REPOST = "repost"
    THREAD = "thread"
    POLL = "poll"
    DM = "dm"
    DELETE = "delete"
    EDIT = "edit"
    PIN = "pin"
    FOLLOW = "follow"
    UNFOLLOW = "unfollow"
    LIKE = "like"
    UNLIKE = "unlike"
    BOOKMARK = "bookmark"
    BLOCK = "block"
    MUTE = "mute"
    LIST_CHANGE = "list_change"
    PROFILE_CHANGE = "profile_change"
    MEDIA_UPLOAD = "media_upload"
    COMMUNITY_POST = "community_post"
    COMMUNITY_NOTE = "community_note"
    SCHEDULE = "schedule"
    CAMPAIGN_LAUNCH = "campaign_launch"
    AUTOMATED_REPLY_RULE = "automated_reply_rule"
    APPROVED_ANSWER = "approved_answer"
    PERSONA_CHANGE = "persona_change"
    STANCE_CHANGE = "stance_change"
    ROLE_GRANT = "role_grant"
    DATA_EXPORT = "data_export"
    MEMORY_FORGET = "memory_forget"
    RETENTION_CHANGE = "retention_change"
    LEGAL_HOLD_RELEASE = "legal_hold_release"
    KILL_SWITCH_RELEASE = "kill_switch_release"
    X_ACCOUNT_CONNECT = "x_account_connect"
    WEBHOOK_CREATE = "webhook_create"
    MODEL_ROUTE_CHANGE = "model_route_change"
    PLUGIN_INSTALL = "plugin_install"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ApprovalMode(StrEnum):
    AUTOMATIC = "automatic"  # no person; allowed only by an auto-approve rule
    SINGLE = "single"  # any one approver
    N_OF_M = "n_of_m"  # N distinct approvers out of a pool
    SEQUENTIAL = "sequential"  # a chain of steps, in order
    FOUR_EYES = "four_eyes"  # the actor plus one other, never the actor alone


class ApproverKind(StrEnum):
    ROLE = "role"
    MEMBER = "member"
    DIRECTORY_GROUP = "directory_group"
    ORG_UNIT_HEAD = "org_unit_head"
    ACCOUNT_OWNER = "account_owner"  # whoever owns the X account in the workspace


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    EXPIRED = "expired"
    ESCALATED = "escalated"
    CANCELLED = "cancelled"
    SUPERSEDED = "superseded"  # the draft changed after the request was made


class DecisionKind(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CHANGES = "request_changes"
    EDIT_AND_APPROVE = "edit_and_approve"
    ABSTAIN = "abstain"


class DecisionSurface(StrEnum):
    """Where a decision was taken; each is its own option."""

    CHAT_CARD = "chat_card"
    WEB = "web"
    EMAIL = "email"
    API = "api"
    MOBILE_PUSH = "mobile_push"
    EXTERNAL_SYSTEM = "external_system"  # an approval bridge (ServiceNow, Jira...)


class ExpiryAction(StrEnum):
    """What happens to a request nobody decided in time."""

    EXPIRE = "expire"
    ESCALATE = "escalate"
    REJECT = "reject"


class KillScope(StrEnum):
    TENANT = "tenant"
    WORKSPACE = "workspace"
    X_ACCOUNT = "x_account"
    ACTION_TYPE = "action_type"  # one kind of action everywhere (e.g. every DM)
    AUTONOMOUS = "autonomous"  # only what the agent does without a person's approval


@dataclass(frozen=True, slots=True)
class ApproverRef:
    kind: ApproverKind
    ref: str  # a role key, a member id, a group name or an org unit id


@dataclass(frozen=True, slots=True)
class ApprovalStep:
    """One step of a chain: *required* distinct approvers from *approvers*."""

    approvers: tuple[ApproverRef, ...]
    required: int = 1
    sla_minutes: int = 0  # 0: no SLA alert


@dataclass(frozen=True, slots=True)
class AutoApproveRule:
    """When a request needs no person: from an approved template, or at a low risk."""

    template_ids: tuple[UUID, ...] = ()
    max_risk: RiskLevel | None = None
    max_per_day: int = 0
    only_hours: str = ""  # e.g. "08:00-20:00 Asia/Kuwait"


@dataclass(frozen=True, slots=True)
class ApprovalPolicy:
    id: ApprovalPolicyId
    name: str
    action_types: frozenset[str]
    mode: ApprovalMode
    steps: tuple[ApprovalStep, ...] = ()
    workspace_id: WorkspaceId | None = None
    x_account_ids: frozenset[UUID] = frozenset()  # empty: every account
    min_risk: RiskLevel = RiskLevel.LOW
    auto_approve: AutoApproveRule | None = None
    expires_after_minutes: int = 0  # 0: never
    on_expiry: ExpiryAction = ExpiryAction.EXPIRE
    escalate_to: tuple[ApproverRef, ...] = ()
    allow_edit_before_approve: bool = True
    require_comment_on_reject: bool = True
    surfaces: frozenset[DecisionSurface] = frozenset(DecisionSurface)
    priority: int = 0
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    id: ApprovalRequestId
    action: str
    subject_kind: str  # "x_draft", "role_grant", "data_export"...
    subject_id: UUID
    summary: str
    risk: RiskLevel
    status: RequestStatus
    created_at: datetime
    policy_id: ApprovalPolicyId | None = None
    workspace_id: WorkspaceId | None = None
    x_account_id: UUID | None = None
    step_index: int = 0
    requested_by: MemberId | None = None  # None: the agent asked
    expires_at: datetime | None = None
    #: A digest of the subject as it was when asked; a changed subject supersedes the request.
    subject_digest: str = ""


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    id: ApprovalDecisionId
    request_id: ApprovalRequestId
    decided_by: MemberId
    kind: DecisionKind
    surface: DecisionSurface
    at: datetime
    comment: str = ""
    step_index: int = 0
    on_behalf_of: MemberId | None = None  # a delegate deciding for someone away
    edited_text: str | None = None


@dataclass(frozen=True, slots=True)
class RequestQuery:
    status: RequestStatus | None = RequestStatus.PENDING
    workspace_id: WorkspaceId | None = None
    x_account_id: UUID | None = None
    action: str | None = None
    awaiting_member: MemberId | None = None  # requests this member may decide now


@dataclass(frozen=True, slots=True)
class DraftComment:
    id: CommentId
    request_id: ApprovalRequestId
    author: MemberId
    text: str
    at: datetime
    #: Character range of the draft the comment is about, when it is about a part.
    span: tuple[int, int] | None = None
    resolved: bool = False


@dataclass(frozen=True, slots=True)
class Delegation:
    """Someone decides in another's place while they are away."""

    id: DelegationId
    from_member: MemberId
    to_member: MemberId
    starts_at: datetime
    ends_at: datetime
    workspace_id: WorkspaceId | None = None
    reason: str = ""
    auto_reply: str = ""


@dataclass(frozen=True, slots=True)
class KillSwitch:
    id: KillSwitchId
    scope: KillScope
    engaged: bool
    reason: str
    engaged_by: MemberId | None
    at: datetime
    scope_id: UUID | None = None
    action: str | None = None  # for ACTION_TYPE


@dataclass(frozen=True, slots=True)
class BridgeTicket:
    """A request mirrored into an outside approval system."""

    external_id: str
    url: str = ""
    fields: Mapping[str, str] = field(default_factory=dict)


class ApprovalStore(Port):
    """Policies, requests, decisions, comments and delegations.

    Tables ``approval_policies``, ``approval_requests``, ``approval_decisions``,
    ``draft_comments`` and ``delegations``.
    """

    @abstractmethod
    async def list_policies(
        self, ctx: Context, workspace_id: WorkspaceId | None = None
    ) -> tuple[ApprovalPolicy, ...]:
        """Every policy, optionally of one workspace."""

    @abstractmethod
    async def get_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> ApprovalPolicy:
        """One policy."""

    @abstractmethod
    async def save_policy(self, ctx: Context, policy: ApprovalPolicy) -> ApprovalPolicy:
        """Create or change a policy."""

    @abstractmethod
    async def delete_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> None:
        """Delete a policy."""

    @abstractmethod
    async def matching_policies(
        self, ctx: Context, action: str, *, x_account_id: UUID | None, risk: RiskLevel
    ) -> tuple[ApprovalPolicy, ...]:
        """Policies that match, highest priority first; the strictest one wins."""

    @abstractmethod
    async def create_request(self, ctx: Context, request: ApprovalRequest) -> ApprovalRequest:
        """Record a new request."""

    @abstractmethod
    async def get_request(self, ctx: Context, request_id: ApprovalRequestId) -> ApprovalRequest:
        """One request."""

    @abstractmethod
    async def list_requests(
        self, ctx: Context, page: PageRequest, query: RequestQuery
    ) -> PageOf[ApprovalRequest]:
        """The approvals queue."""

    @abstractmethod
    async def record_decision(self, ctx: Context, decision: ApprovalDecision) -> ApprovalRequest:
        """Record a decision and move the request on, in one step; a decided step takes no second one."""

    @abstractmethod
    async def decisions_of(self, ctx: Context, request_id: ApprovalRequestId) -> tuple[ApprovalDecision, ...]:
        """Every decision on a request, in order."""

    @abstractmethod
    async def set_status(
        self, ctx: Context, request_id: ApprovalRequestId, status: RequestStatus, reason: str
    ) -> ApprovalRequest:
        """Expire, escalate, cancel or supersede a request."""

    @abstractmethod
    async def due(self, ctx: Context, now: datetime) -> tuple[ApprovalRequest, ...]:
        """Pending requests past their expiry or SLA at *now*."""

    @abstractmethod
    async def add_comment(self, ctx: Context, comment: DraftComment) -> DraftComment:
        """Comment on a request's draft."""

    @abstractmethod
    async def list_comments(self, ctx: Context, request_id: ApprovalRequestId) -> tuple[DraftComment, ...]:
        """A request's comments."""

    @abstractmethod
    async def resolve_comment(self, ctx: Context, comment_id: CommentId) -> None:
        """Mark a comment resolved."""

    @abstractmethod
    async def save_delegation(self, ctx: Context, delegation: Delegation) -> Delegation:
        """Create or change a delegation."""

    @abstractmethod
    async def list_delegations(
        self, ctx: Context, member_id: MemberId | None = None
    ) -> tuple[Delegation, ...]:
        """Delegations, optionally from or to one member."""

    @abstractmethod
    async def end_delegation(self, ctx: Context, delegation_id: DelegationId) -> None:
        """End a delegation now."""

    @abstractmethod
    async def delegate_of(self, ctx: Context, member_id: MemberId, at: datetime) -> MemberId | None:
        """Who decides for *member_id* at *at*, if anyone."""


class KillSwitchPort(Port):
    """The stop-all switch (``kill_switches``): checked before every outward action."""

    @abstractmethod
    async def engage(
        self,
        ctx: Context,
        scope: KillScope,
        reason: str,
        *,
        scope_id: UUID | None = None,
        action: str | None = None,
    ) -> KillSwitch:
        """Stop everything in a scope now."""

    @abstractmethod
    async def release(self, ctx: Context, switch_id: KillSwitchId, reason: str) -> KillSwitch:
        """Let a scope act again."""

    @abstractmethod
    async def engaged_for(
        self,
        ctx: Context,
        *,
        workspace_id: WorkspaceId | None,
        x_account_id: UUID | None,
        action: str,
        autonomous: bool,
    ) -> KillSwitch | None:
        """The switch that stops this action, if any. Fails closed: an error reads as engaged."""

    @abstractmethod
    async def list_switches(self, ctx: Context) -> tuple[KillSwitch, ...]:
        """Switches engaged now."""

    @abstractmethod
    async def history(self, ctx: Context, page: PageRequest) -> PageOf[KillSwitch]:
        """Every engagement and release."""


class ApprovalBridgePort(Port):
    """An outside approval system an organisation already uses (a ticketing or workflow tool)."""

    @abstractmethod
    async def submit(self, ctx: Context, request: ApprovalRequest, text: str) -> BridgeTicket:
        """Mirror a request into the outside system."""

    @abstractmethod
    async def fetch_decision(self, ctx: Context, ticket: BridgeTicket) -> DecisionKind | None:
        """The outside system's decision, ``None`` while it waits."""

    @abstractmethod
    async def cancel(self, ctx: Context, ticket: BridgeTicket, reason: str) -> None:
        """Withdraw a mirrored request."""

    @tenantless
    @abstractmethod
    async def parse_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[str, DecisionKind] | None:
        """An outside system's callback: the ticket id and its decision."""

    @tenantless
    @abstractmethod
    async def verify_callback(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        """Whether a callback is signed by the outside system."""
