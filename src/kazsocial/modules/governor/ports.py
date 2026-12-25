"""Approvals: who must agree before KazSocial acts, and the stop-all switch.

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
from datetime import datetime, time
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType, Protocol
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import MemberId, TenantId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Port, tenantless
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    DraftId,
    InteractionId,
    NetworkPersonId,
    ProposedAction,
)
from kazsocial.modules.tenancy.ports import RoleId

ApprovalPolicyId = NewType("ApprovalPolicyId", UUID)

#: Actions that only take words out of something already sent. No stop switch
#: holds one back: a switch stops sending, and these say nothing new.
CARD_CLEANUP: Final = "channel.card_cleanup"
REMOVAL_ONLY_ACTIONS: Final = frozenset({CARD_CLEANUP})
ApprovalRequestId = NewType("ApprovalRequestId", UUID)
ApprovalDecisionId = NewType("ApprovalDecisionId", UUID)
DelegationId = NewType("DelegationId", UUID)
KillSwitchId = NewType("KillSwitchId", UUID)
CommentId = NewType("CommentId", UUID)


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
    ACCOUNT_OWNER = "account_owner"  # whoever owns the connected account in the workspace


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
    ACCOUNT = "account"
    ACTION_TYPE = "action_type"  # one kind of action everywhere (e.g. every DM)
    AUTONOMOUS = "autonomous"  # only what the agent does without a person's approval


@dataclass(frozen=True, slots=True)
class JudgedAction(ProposedAction):
    """A proposed action with what storage says about it, as a floor is shown it.

    The core reads these four over whatever a caller set. Empty or None means
    not stored, or nothing to read: a floor that needs one treats that as no
    permission. The core passes a plain ``ProposedAction`` when there is nothing
    to read, so a floor reads them with ``getattr(proposed, name, None)``.
    """

    #: The registered kind of the interaction being answered, and its time.
    answered_kind: str = ""
    answered_at: datetime | None = None
    #: Whether a free-form private reply is inside the account's window now.
    reply_window_open: bool | None = None
    #: Whether the person blocked the account.
    person_blocked: bool | None = None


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
    account_ids: frozenset[ConnectedAccountId] = frozenset()  # empty: every account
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
    subject_kind: str  # "draft", "role_grant", "data_export"...
    subject_id: UUID
    summary: str
    risk: RiskLevel
    status: RequestStatus
    created_at: datetime
    policy_id: ApprovalPolicyId | None = None
    workspace_id: WorkspaceId | None = None
    account_id: ConnectedAccountId | None = None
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
    account_id: ConnectedAccountId | None = None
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
        self, ctx: Context, action: str, *, account_id: ConnectedAccountId | None, risk: RiskLevel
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
        """Stop everything in a scope now.

        An ``ACTION_TYPE`` switch names one action: an action's id, or
        ``channel.card`` for approval cards. No other scope takes one. A switch
        that could never be found is refused.
        """

    @abstractmethod
    async def release(self, ctx: Context, switch_id: KillSwitchId, reason: str) -> KillSwitch:
        """Let a scope act again."""

    @abstractmethod
    async def engaged_for(
        self,
        ctx: Context,
        *,
        workspace_id: WorkspaceId | None,
        account_id: ConnectedAccountId | None,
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


# -- tool tiers and tool policies (moved from tools) --------------------------------

class ToolTier(StrEnum):
    SAFE = "safe"
    GATED = "gated"
    DANGER = "danger"


class ToolDecision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True, slots=True)
class ToolPolicy:
    """Whether a tool may run for a tenant, a workspace or one connected account (``tool_policies``)."""

    __columns__: ClassVar[dict[str, object]] = {"tool_name": "tool"}

    tool_name: str
    tier: ToolTier
    decision: ToolDecision
    workspace_id: WorkspaceId | None = None
    account_id: ConnectedAccountId | None = None
    max_calls_per_run: int | None = None
    approver_role: str | None = None
    version: int = 0  # the version that was read; 0 for a new row
    id: UUID | None = None  # the stored row


class ToolPolicyStorePort(Port):
    """Whether each tool may run, and how (``tool_policies``). With no policy, a tool is denied."""

    @abstractmethod
    async def tool_policies(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ToolPolicy, ...]:
        """Every policy of the tenant, or of one workspace."""

    @abstractmethod
    async def save_tool_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        """Add or change a policy."""

    @abstractmethod
    async def remove_tool_policy(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None
    ) -> None:
        """Remove a policy: the tool is denied again."""


# -- subjects, escalation, timing, engagement, caps and crisis (moved from behaviour) ----

SubjectPolicyId = NewType("SubjectPolicyId", UUID)
EscalationRuleId = NewType("EscalationRuleId", UUID)
EscalationId = NewType("EscalationId", UUID)
QuietHoursId = NewType("QuietHoursId", UUID)
BlackoutPeriodId = NewType("BlackoutPeriodId", UUID)


class SubjectLevel(StrEnum):
    ALLOWED = "allowed"
    CAREFUL = "careful"  # every draft on it goes to a person
    FORBIDDEN = "forbidden"


class EscalationTrigger(StrEnum):
    COMPLAINT = "complaint"
    LEGAL = "legal"
    CRISIS = "crisis"
    VIP = "vip"
    THREAT = "threat"
    SELF_HARM = "self_harm"
    MEDIA_INQUIRY = "media_inquiry"
    OFFICIAL_INQUIRY = "official_inquiry"  # a regulator or another government body
    DATA_REQUEST = "data_request"  # a privacy request made on X
    REPEATED_CONTACT = "repeated_contact"
    SENTIMENT_SPIKE = "sentiment_spike"
    NO_ANSWER = "no_answer"  # no stance, no knowledge: the agent must not guess


class EscalationState(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class QuietAction(StrEnum):
    HOLD = "hold"  # draft, hold until the quiet time ends
    DRAFT_ONLY = "draft_only"  # draft for a person, never post on its own
    SKIP = "skip"


class BlackoutReason(StrEnum):
    NATIONAL_MOURNING = "national_mourning"
    SENSITIVE_DATE = "sensitive_date"
    ELECTION_SILENCE = "election_silence"
    CRISIS = "crisis"
    CUSTOM = "custom"


class CrisisLevel(StrEnum):
    NONE = "none"
    WATCH = "watch"  # every reply needs approval
    ACTIVE = "active"  # holding statements only; campaigns paused


@dataclass(frozen=True, slots=True)
class SubjectPolicy:
    """Whether a subject is allowed, needs care, or is forbidden (``subject_policies``)."""

    __columns__: ClassVar[dict[str, object]] = {"note": ("note_en", "note_ar")}

    id: SubjectPolicyId
    subject: str
    terms: tuple[str, ...]
    level: SubjectLevel
    note: Bilingual | None = None
    applies_to_incoming: bool = True
    applies_to_outgoing: bool = True
    archived: bool = False


@dataclass(frozen=True, slots=True)
class EscalationRule:
    """When a conversation goes to a person (``escalation_rules``)."""

    __columns__: ClassVar[dict[str, object]] = {"route_to_role": "target_role_id", "conditions": "condition"}

    id: EscalationRuleId
    trigger: EscalationTrigger
    route_to_role: RoleId
    priority: str = "normal"  # low, normal, high or urgent
    conditions: Mapping[str, str] = field(default_factory=dict)
    hold_reply: bool = True  # nothing is posted until a person acts
    respond_within_minutes: int | None = None
    holding_template_id: UUID | None = None  # a behaviour response template
    archived: bool = False


@dataclass(frozen=True, slots=True)
class Escalation:
    """One conversation handed to a person."""

    id: EscalationId
    trigger: EscalationTrigger
    state: EscalationState
    raised_at: datetime
    reason: str
    account_id: ConnectedAccountId | None = None
    person_id: NetworkPersonId | None = None
    interaction_id: InteractionId | None = None
    rule_id: EscalationRuleId | None = None
    assignee: MemberId | None = None
    resolved_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class QuietHours:
    """Times an account does not post on its own (``quiet_hours``)."""

    __columns__: ClassVar[dict[str, object]] = {
        "start": "starts_at_local", "end": "ends_at_local", "time_zone": "timezone"}

    id: QuietHoursId
    weekdays: tuple[int, ...]  # 0 is Monday
    start: time
    end: time
    time_zone: str
    action: QuietAction = QuietAction.HOLD
    account_id: ConnectedAccountId | None = None
    archived: bool = False
    workspace_id: WorkspaceId | None = None  # None: every workspace of the organisation


@dataclass(frozen=True, slots=True)
class BlackoutPeriod:
    """Dates when nothing is posted (``blackout_periods``)."""

    __columns__: ClassVar[dict[str, object]] = {
        "start": "starts_at", "end": "ends_at", "note": ("note_en", "note_ar")}

    id: BlackoutPeriodId
    reason: BlackoutReason
    start: datetime
    end: datetime
    note: Bilingual | None = None
    account_ids: tuple[ConnectedAccountId, ...] = ()  # empty: every account of the workspace
    allow_essential: bool = True  # public-safety information may still go out
    archived: bool = False
    workspace_id: WorkspaceId | None = None  # None: every workspace of the organisation


@dataclass(frozen=True, slots=True)
class EngagementRules:
    """Who an account answers at all."""

    account_id: ConnectedAccountId
    verified_only: bool = False
    min_followers: int = 0
    min_account_age_days: int = 0
    ignore_suspected_bots: bool = True
    languages: tuple[str, ...] = ()  # empty: any language
    max_replies_per_person_per_day: int | None = None
    answer_replies_to_replies: bool = True


@dataclass(frozen=True, slots=True)
class PostingCaps:
    """How often an account may post."""

    account_id: ConnectedAccountId
    posts_per_hour: int | None = None
    posts_per_day: int | None = None
    replies_per_hour: int | None = None
    replies_per_day: int | None = None
    dms_per_day: int | None = None
    min_gap_minutes: int = 0


@dataclass(frozen=True, slots=True)
class CrisisMode:
    workspace_id: WorkspaceId
    level: CrisisLevel
    since: datetime | None = None
    declared_by: MemberId | None = None
    holding_template_id: UUID | None = None  # a behaviour response template
    note: str = ""


class PolicyStorePort(Port):
    """The organisation's rules for when the agent acts.

    Subjects, escalation, timing, engagement, posting caps and crisis mode.
    """

    @abstractmethod
    async def subject_policies(self, ctx: Context) -> tuple[SubjectPolicy, ...]:
        """Every subject policy."""

    @abstractmethod
    async def subject_policy_versions(self, ctx: Context) -> dict[SubjectPolicyId, datetime]:
        """``id -> updated_at`` of every subject policy."""

    @abstractmethod
    async def save_subject_policy(
        self, ctx: Context, policy: SubjectPolicy, version: datetime | None = None
    ) -> SubjectPolicyId:
        """Add or change a subject policy."""

    @abstractmethod
    async def escalation_rules(self, ctx: Context) -> tuple[EscalationRule, ...]:
        """Every escalation rule."""

    @abstractmethod
    async def save_escalation_rule(self, ctx: Context, rule: EscalationRule) -> EscalationRuleId:
        """Add or change an escalation rule."""

    @abstractmethod
    async def quiet_hours(self, ctx: Context) -> tuple[QuietHours, ...]:
        """Every quiet-hours rule."""

    @abstractmethod
    async def save_quiet_hours(self, ctx: Context, quiet: QuietHours) -> QuietHoursId:
        """Add or change quiet hours."""

    @abstractmethod
    async def blackout_periods(self, ctx: Context, since: datetime | None) -> tuple[BlackoutPeriod, ...]:
        """Blackout periods that end after *since*, or all of them."""

    @abstractmethod
    async def save_blackout_period(self, ctx: Context, period: BlackoutPeriod) -> BlackoutPeriodId:
        """Add or change a blackout period."""

    @abstractmethod
    async def engagement_rules(self, ctx: Context, account_id: ConnectedAccountId) -> EngagementRules | None:
        """Who the account answers."""

    @abstractmethod
    async def save_engagement_rules(self, ctx: Context, rules: EngagementRules) -> None:
        """Set who the account answers."""

    @abstractmethod
    async def posting_caps(self, ctx: Context, account_id: ConnectedAccountId) -> PostingCaps | None:
        """How often the account may post."""

    @abstractmethod
    async def save_posting_caps(self, ctx: Context, caps: PostingCaps) -> None:
        """Set how often the account may post."""

    @abstractmethod
    async def crisis_mode(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        """The workspace's crisis level."""

    @abstractmethod
    async def set_crisis_mode(self, ctx: Context, mode: CrisisMode) -> None:
        """Change the workspace's crisis level."""

    @abstractmethod
    async def raise_escalation(self, ctx: Context, escalation: Escalation) -> EscalationId:
        """Record a conversation handed to a person."""

    @abstractmethod
    async def update_escalation(
        self, ctx: Context, escalation_id: EscalationId, state: EscalationState,
        assignee: MemberId | None, note: str = "",
    ) -> None:
        """Acknowledge, assign, resolve or dismiss an escalation."""

    @abstractmethod
    async def escalations(self, ctx: Context, state: EscalationState | None) -> tuple[Escalation, ...]:
        """Escalations in *state*; with none named, those not finished. Oldest first."""

    @abstractmethod
    async def allowed_since(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[tuple, ...]:
        """What was allowed for the account since then: (when, action, interaction, draft, decision)."""


# -- the decision: circuits, the check order, decisions and permits ------------------
# The governor answers one question: may this action happen now? It decides in one fixed order
# and stops at the first refusal (CHECK_ORDER). Only an allowed decision becomes a Permit, and
# only the governor creates one (docs/08-modules.md, "Governor and flows").

CircuitId = NewType("CircuitId", UUID)
DecisionId = NewType("DecisionId", UUID)


class UseKind(StrEnum):
    """What a person asks of the agent: each kind has its own circuit."""

    SUMMON = "summon"  # the person called the agent into a public thread
    MENTION = "mention"  # the person mentioned the account
    PRIVATE_MESSAGE = "private_message"  # the person wrote privately first
    CHAT = "chat"  # a network's chat, such as X Chat


class CircuitMode(StrEnum):
    """Who may use the agent for one kind of use."""

    OPEN = "open"  # anyone, with per-person rate limits and the blocklist
    ALLOWLIST = "allowlist"  # named people, network lists or groups of people
    CLOSED = "closed"  # named people and members only


class ClosedResponse(StrEnum):
    """What someone outside a circuit gets."""

    SILENCE = "silence"
    POLITE_REFUSAL = "polite_refusal"


class TrustLevel(StrEnum):
    """How much the agent may do on its own inside a circuit."""

    DRAFT_ONLY = "draft_only"  # it drafts; a person sends
    ASK_FIRST = "ask_first"  # it may send once a person approves
    ON_ITS_OWN = "on_its_own"  # it sends within every other rule


class CheckStep(StrEnum):
    """One step of the governor's check."""

    STOP_ALL = "stop_all"
    NETWORK_FLOOR = "network_floor"  # the network's own rules, which no setting loosens
    CIRCUIT = "circuit"
    FEATURE = "feature"  # is the feature on for this organisation and account?
    QUOTA = "quota"  # quotas, rate limits, posting caps, quiet hours and blackouts
    SUBJECT = "subject"
    MODERATION = "moderation"
    APPROVAL = "approval"


#: The fixed order of the check; the first refusal ends it.
CHECK_ORDER: Final[tuple[CheckStep, ...]] = tuple(CheckStep)


class Outcome(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"  # allowed once a person approves (an approval request is open)
    HOLD = "hold"  # allowed later, such as after quiet hours


@dataclass(frozen=True, slots=True)
class Circuit:
    """``governor_circuits``: who may use the agent for one kind of use, on one connected account."""

    __columns__: ClassVar[dict[str, object]] = {"allowed_people": "allowed_person_ids"}

    id: CircuitId
    account_id: ConnectedAccountId
    use: UseKind
    mode: CircuitMode
    trust: TrustLevel = TrustLevel.DRAFT_ONLY
    #: For an allowlist or a closed circuit: named people, network lists, and groups (person tags).
    allowed_people: tuple[NetworkPersonId, ...] = ()
    allowed_lists: tuple[str, ...] = ()
    allowed_tags: tuple[str, ...] = ()
    members_allowed: bool = True
    closed_response: ClosedResponse = ClosedResponse.SILENCE
    #: For an open circuit: the most a person may ask in a day; None for no limit.
    per_person_per_day: int | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class Decision:
    """``governor_decisions``: one answer to "may this action happen now?", kept for the audit."""

    __columns__: ClassVar[dict[str, object]] = {"reason": ("reason_en", "reason_ar")}

    id: DecisionId
    action: str  # a registered action kind, such as conversations.reply
    account_id: ConnectedAccountId
    outcome: Outcome
    decided_at: datetime
    #: The step that refused, asked or held; None when every step allowed.
    step: CheckStep | None = None
    reason: Bilingual | None = None
    use: UseKind | None = None
    interaction_id: InteractionId | None = None
    person_id: NetworkPersonId | None = None
    approval_request_id: ApprovalRequestId | None = None
    floor_ids: tuple[str, ...] = ()  # the network floors that applied
    #: The draft this decision allows. A permit for a different draft is refused.
    draft_id: DraftId | None = None
    draft_version: int | None = None
    content_digest: str = ""
    #: True for a deny because a read failed. It permits nothing and it is not a
    #: no: the caller keeps the work and asks again.
    unread: bool = False
    #: For HOLD: when to ask again. The caller keeps the work until then.
    not_before: datetime | None = None


class CircuitStorePort(Port):
    """The circuits of each connected account (``governor_circuits``)."""

    @abstractmethod
    async def circuits(self, ctx: Context, account_id: ConnectedAccountId) -> tuple[Circuit, ...]:
        """Every circuit of an account, one per kind of use."""

    @abstractmethod
    async def save_circuit(self, ctx: Context, circuit: Circuit) -> CircuitId:
        """Add or change a circuit."""


class DecisionLogPort(Port):
    """Every decision the governor made (``governor_decisions``)."""

    @abstractmethod
    async def record(self, ctx: Context, decision: Decision) -> DecisionId:
        """Keep a decision before anything acts on it."""

    @abstractmethod
    async def get(self, ctx: Context, decision_id: DecisionId) -> Decision:
        """One decision."""


# -- the service other modules use ---------------------------------------------------


class GovernorService(Protocol):
    """The governor, as other modules ask it. Implemented by
    ``kazsocial.modules.governor.services.decide``."""

    async def decide(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None = None, *,
        requires_approval: bool = False, approval_policy_id=None,
    ) -> Decision:
        """May *proposed* happen now? Every step of CHECK_ORDER, in order; the decision is logged.

        A flow that requires approval, or names a policy, is never allowed
        without a matching approved request.
        """
        ...

    async def recheck(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None,
        decision_id: DecisionId, *, requires_approval: bool = False,
        approval_policy_id: ApprovalPolicyId | None = None,
    ) -> Decision | None:
        """What can change since the decision, asked again at the handoff. None: send."""
        ...

    async def permit(self, ctx: Context, decision_id: DecisionId) -> Permit:
        """Leave for one allowed action, for seconds; refused for any decision that did not allow it."""
        ...


ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    UseKind: {
        UseKind.SUMMON: B("Summons", "الاستدعاء"),
        UseKind.MENTION: B("Mentions", "الإشارات"),
        UseKind.PRIVATE_MESSAGE: B("Private messages", "الرسائل الخاصة"),
        UseKind.CHAT: B("Network chat", "محادثات المنصة"),
    },
    CircuitMode: {
        CircuitMode.OPEN: B("Open: anyone", "مفتوحة: للجميع"),
        CircuitMode.ALLOWLIST: B("Allowlist: named people and groups", "قائمة مسموحة: أشخاص ومجموعات محددة"),
        CircuitMode.CLOSED: B("Closed: named people and members only", "مغلقة: أشخاص محددون والأعضاء فقط"),
    },
    ClosedResponse: {
        ClosedResponse.SILENCE: B("Silence", "صمت"),
        ClosedResponse.POLITE_REFUSAL: B("A polite refusal", "اعتذار مهذّب"),
    },
    TrustLevel: {
        TrustLevel.DRAFT_ONLY: B("Draft only: a person sends", "مسودة فقط: يرسلها شخص"),
        TrustLevel.ASK_FIRST: B("Ask first: a person approves", "الاستئذان أولًا: يعتمدها شخص"),
        TrustLevel.ON_ITS_OWN: B("On its own, within every rule", "بنفسه، ضمن كل القواعد"),
    },
    CheckStep: {
        CheckStep.STOP_ALL: B("Stop-all switch", "مفتاح الإيقاف الشامل"),
        CheckStep.NETWORK_FLOOR: B("The network's own rules", "قواعد المنصة نفسها"),
        CheckStep.CIRCUIT: B("Circuit", "الدائرة"),
        CheckStep.FEATURE: B("Feature switched on", "تفعيل الميزة"),
        CheckStep.QUOTA: B("Quotas, caps and timing", "الحصص والحدود والتوقيت"),
        CheckStep.SUBJECT: B("Subject policy", "سياسة الموضوعات"),
        CheckStep.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        CheckStep.APPROVAL: B("Approval", "الاعتماد"),
    },
    Outcome: {
        Outcome.ALLOW: B("Allowed", "مسموح"),
        Outcome.DENY: B("Refused", "مرفوض"),
        Outcome.ASK: B("Needs approval", "يحتاج إلى اعتماد"),
        Outcome.HOLD: B("Held for later", "مؤجّل"),
    },
    ToolTier: {
        ToolTier.SAFE: B("Safe", "آمنة"),
        ToolTier.GATED: B("Needs approval", "تحتاج إلى موافقة"),
        ToolTier.DANGER: B("Dangerous: approval every time", "خطرة: موافقة في كل مرة"),
    },
    ToolDecision: {
        ToolDecision.ALLOW: B("Allow", "سماح"),
        ToolDecision.ASK: B("Ask a person", "سؤال شخص"),
        ToolDecision.DENY: B("Deny", "رفض"),
    },
    SubjectLevel: {
        SubjectLevel.ALLOWED: B("Allowed", "مسموح"),
        SubjectLevel.CAREFUL: B("Careful: a person approves", "بحذر: يعتمده شخص"),
        SubjectLevel.FORBIDDEN: B("Forbidden", "ممنوع"),
    },
    EscalationTrigger: {
        EscalationTrigger.COMPLAINT: B("Complaint", "شكوى"),
        EscalationTrigger.LEGAL: B("Legal matter", "مسألة قانونية"),
        EscalationTrigger.CRISIS: B("Crisis", "أزمة"),
        EscalationTrigger.VIP: B("Important person", "شخصية مهمة"),
        EscalationTrigger.THREAT: B("Threat", "تهديد"),
        EscalationTrigger.SELF_HARM: B("Risk of self-harm", "خطر إيذاء النفس"),
        EscalationTrigger.MEDIA_INQUIRY: B("Media inquiry", "استفسار إعلامي"),
        EscalationTrigger.OFFICIAL_INQUIRY: B("Official inquiry", "استفسار رسمي"),
        EscalationTrigger.DATA_REQUEST: B("Personal data request", "طلب بيانات شخصية"),
        EscalationTrigger.REPEATED_CONTACT: B("Repeated contact", "تواصل متكرر"),
        EscalationTrigger.SENTIMENT_SPIKE: B("Sudden negative mood", "موجة استياء مفاجئة"),
        EscalationTrigger.NO_ANSWER: B("No approved answer", "لا توجد إجابة معتمدة"),
    },
    EscalationState: {
        EscalationState.OPEN: B("Open", "مفتوح"),
        EscalationState.ACKNOWLEDGED: B("Acknowledged", "تم الاستلام"),
        EscalationState.RESOLVED: B("Resolved", "تمت المعالجة"),
        EscalationState.DISMISSED: B("Dismissed", "تم التجاهل"),
    },
    QuietAction: {
        QuietAction.HOLD: B("Hold until later", "التأجيل إلى ما بعد"),
        QuietAction.DRAFT_ONLY: B("Draft only", "مسودة فقط"),
        QuietAction.SKIP: B("Skip", "التخطي"),
    },
    BlackoutReason: {
        BlackoutReason.NATIONAL_MOURNING: B("National mourning", "حداد وطني"),
        BlackoutReason.SENSITIVE_DATE: B("Sensitive date", "تاريخ حساس"),
        BlackoutReason.ELECTION_SILENCE: B("Election silence", "الصمت الانتخابي"),
        BlackoutReason.CRISIS: B("Crisis", "أزمة"),
        BlackoutReason.CUSTOM: B("Other reason", "سبب آخر"),
    },
    CrisisLevel: {
        CrisisLevel.NONE: B("Normal", "الوضع الطبيعي"),
        CrisisLevel.WATCH: B("Watch: every reply approved", "مراقبة: اعتماد كل رد"),
        CrisisLevel.ACTIVE: B("Crisis: holding statements only", "أزمة: البيانات المؤقتة فقط"),
    },
}
