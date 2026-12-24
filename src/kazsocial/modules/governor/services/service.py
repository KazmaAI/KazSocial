"""Asking for approval, taking decisions and keeping requests moving.

One rule says who may decide a request (:meth:`ApprovalService.approvers`),
and every surface (a chat card, the web app, an email link, the API, an
outside system) asks it. The person who asked never decides their own
request, a decision is taken once, and a draft that changed after it was
submitted supersedes the request instead of being published as approved.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import (
    ApprovalBridgePort,
    ApprovalPolicy,
    ApprovalRequest,
    ApprovalRequestId,
    ApprovalStore,
    BridgeTicket,
    CommentId,
    DecisionKind,
    DecisionSurface,
    Delegation,
    DraftComment,
    RequestQuery,
    RiskLevel,
)
from kazsocial.modules.tenancy.ports import PolicyEnginePort, RoleStore


@dataclass(frozen=True, slots=True)
class ApprovalRoute:
    """What a policy says about an action: go ahead, ask, or refuse."""

    needs_approval: bool
    policy: ApprovalPolicy | None = None
    auto_approved_by_rule: bool = False
    refused_reason: str = ""


class ApprovalService:
    """Routes actions to the people who must agree, and records what they decide."""

    def __init__(
        self,
        store: ApprovalStore,
        roles: RoleStore,
        engine: PolicyEnginePort,
        bridges: dict[str, ApprovalBridgePort],
    ) -> None:
        self.store = store
        self.roles = roles
        self.engine = engine
        self.bridges = bridges

    async def route(
        self,
        ctx: Context,
        action: str,
        account_id: ConnectedAccountId | None,
        risk: RiskLevel,
        template_id: UUID | None = None,
    ) -> ApprovalRoute:
        """Which policy applies to an action, and whether it may go ahead without a person."""
        not_wired("approvals.policy.match")

    async def assess_risk(self, ctx: Context, moderation_score: float, flags: frozenset[str]) -> RiskLevel:
        """Turn the moderation area's score and flags into a risk level, by the organisation's thresholds."""
        not_wired("approvals.risk")

    async def check_auto_approve(
        self, ctx: Context, policy: ApprovalPolicy, template_id: UUID | None
    ) -> bool:
        """Whether an auto-approve rule (an approved template, a low risk, a daily cap) covers the action."""
        not_wired("approvals.auto_approve")

    async def request(
        self,
        ctx: Context,
        action: str,
        subject_kind: str,
        subject_id: UUID,
        summary: str,
        risk: RiskLevel,
        account_id: ConnectedAccountId | None = None,
    ) -> ApprovalRequest:
        """Open a request and send its card to every approver of the first step, in their own channel."""
        not_wired("approvals.request")

    async def approvers(self, ctx: Context, request_id: ApprovalRequestId) -> tuple[MemberId, ...]:
        """Who may decide a request now: the one answer every surface asks."""
        not_wired("approvals.approvers")

    async def decide(
        self,
        ctx: Context,
        request_id: ApprovalRequestId,
        kind: DecisionKind,
        surface: DecisionSurface,
        comment: str = "",
    ) -> ApprovalRequest:
        """Approve, reject or ask for changes, once, from the decider's own channel."""
        not_wired("approvals.decide")

    async def edit_and_approve(
        self, ctx: Context, request_id: ApprovalRequestId, edited_text: str, surface: DecisionSurface
    ) -> ApprovalRequest:
        """Correct the draft and approve it in one step; the edit is kept as a new draft version."""
        not_wired("approvals.edit_before_approve")

    async def request_changes(
        self, ctx: Context, request_id: ApprovalRequestId, comment: str
    ) -> ApprovalRequest:
        """Send the draft back to its author with a comment."""
        not_wired("approvals.request_changes")

    async def decide_by_email_link(self, ctx: Context, token: str, kind: DecisionKind) -> ApprovalRequest:
        """A decision from a signed, single-use link in an approval email (it asks to confirm first).

        The API checks the token and builds the organisation's context from it before this is called.
        """
        not_wired("approvals.surface.email_link")

    async def cancel(self, ctx: Context, request_id: ApprovalRequestId, reason: str) -> ApprovalRequest:
        """Withdraw a request; its cards are updated everywhere."""
        not_wired("approvals.cancel")

    async def supersede_on_change(self, ctx: Context, subject_kind: str, subject_id: UUID) -> int:
        """Supersede pending requests whose subject changed after they were asked."""
        not_wired("approvals.supersede")

    async def comment(
        self, ctx: Context, request_id: ApprovalRequestId, text: str, span: tuple[int, int] | None = None
    ) -> DraftComment:
        """Comment on a draft under review, optionally on one part of it."""
        not_wired("approvals.comments")

    async def resolve_comment(self, ctx: Context, comment_id: CommentId) -> None:
        """Mark a comment resolved."""
        not_wired("approvals.comments")

    async def queue(self, ctx: Context, page: PageRequest, query: RequestQuery) -> PageOf[ApprovalRequest]:
        """The approvals queue: what waits for whom."""
        not_wired("approvals.queue")

    async def expire_due(self, ctx: Context, now: datetime) -> int:
        """Expire, reject or escalate requests past their time, as each policy says."""
        not_wired("approvals.expiry")

    async def escalate(self, ctx: Context, request_id: ApprovalRequestId, reason: str) -> ApprovalRequest:
        """Send a request to the policy's escalation approvers."""
        not_wired("approvals.escalation")

    async def sla_alerts(self, ctx: Context, now: datetime) -> int:
        """Remind approvers, then their managers, when a step is past its SLA."""
        not_wired("approvals.sla_alerts")

    async def delegate(
        self, ctx: Context, to_member: MemberId, starts_at: datetime, ends_at: datetime, reason: str = ""
    ) -> Delegation:
        """Let someone decide in one's place for a time (out of office)."""
        not_wired("approvals.delegation")

    async def submit_to_bridge(
        self, ctx: Context, request_id: ApprovalRequestId, bridge: str
    ) -> BridgeTicket:
        """Mirror a request into an outside approval system and follow its decision."""
        not_wired("approvals.bridge")

    async def override(
        self, ctx: Context, request_id: ApprovalRequestId, kind: DecisionKind, reason: str
    ) -> ApprovalRequest:
        """An owner decides outside the chain in an emergency; recorded and announced to the approvers."""
        not_wired("approvals.override")
