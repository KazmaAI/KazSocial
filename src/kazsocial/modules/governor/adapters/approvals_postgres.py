"""Postgres stores of the approvals area: policies, requests, decisions, comments, delegations and the stop-
all switch."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.governor.adapters import policy_sql
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import (
    ApprovalDecision,
    ApprovalPolicy,
    ApprovalPolicyId,
    ApprovalRequest,
    ApprovalRequestId,
    ApprovalStore,
    CommentId,
    Delegation,
    DelegationId,
    DraftComment,
    KillScope,
    KillSwitch,
    KillSwitchId,
    KillSwitchPort,
    RequestQuery,
    RequestStatus,
    RiskLevel,
)
from kazsocial.kernel.base import Adapter
from kazsocial.modules.governor.adapters import rule_sql


class PostgresApprovalStore(Adapter, ApprovalStore):
    """Policies, requests, decisions and delegations, in approval_policies, approval_requests,
    approval_decisions and delegations.

    The policy methods work; the rest raise ``NotWired``.
    """

    option_id = "approvals.store.postgres"

    async def list_policies(
        self, ctx: Context, workspace_id: WorkspaceId | None = None
    ) -> tuple[ApprovalPolicy, ...]:
        return await policy_sql.list_policies(self, ctx, workspace_id)

    async def get_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> ApprovalPolicy:
        return await policy_sql.get_policy(self, ctx, policy_id)

    async def save_policy(self, ctx: Context, policy: ApprovalPolicy) -> ApprovalPolicy:
        return await policy_sql.save_policy(self, ctx, policy)

    async def delete_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> None:
        await policy_sql.delete_policy(self, ctx, policy_id)

    async def policy_history(self, ctx: Context, policy_id: ApprovalPolicyId) -> tuple[dict, ...]:
        """Who changed this policy and what they saved, oldest first."""
        return await policy_sql.history(self, ctx, policy_id)

    async def matching_policies(
        self, ctx: Context, action: str, *, account_id: ConnectedAccountId | None, risk: RiskLevel
    ) -> tuple[ApprovalPolicy, ...]:
        return await policy_sql.matching_policies(self, ctx, action, account_id)

    async def create_request(self, ctx: Context, request: ApprovalRequest) -> ApprovalRequest:
        self._not_wired()

    async def get_request(self, ctx: Context, request_id: ApprovalRequestId) -> ApprovalRequest:
        self._not_wired()

    async def list_requests(
        self, ctx: Context, page: PageRequest, query: RequestQuery
    ) -> PageOf[ApprovalRequest]:
        self._not_wired()

    async def record_decision(self, ctx: Context, decision: ApprovalDecision) -> ApprovalRequest:
        self._not_wired()

    async def decisions_of(self, ctx: Context, request_id: ApprovalRequestId) -> tuple[ApprovalDecision, ...]:
        self._not_wired()

    async def set_status(
        self, ctx: Context, request_id: ApprovalRequestId, status: RequestStatus, reason: str
    ) -> ApprovalRequest:
        self._not_wired()

    async def due(self, ctx: Context, now: datetime) -> tuple[ApprovalRequest, ...]:
        self._not_wired()

    async def add_comment(self, ctx: Context, comment: DraftComment) -> DraftComment:
        self._not_wired()

    async def list_comments(self, ctx: Context, request_id: ApprovalRequestId) -> tuple[DraftComment, ...]:
        self._not_wired()

    async def resolve_comment(self, ctx: Context, comment_id: CommentId) -> None:
        self._not_wired()

    async def save_delegation(self, ctx: Context, delegation: Delegation) -> Delegation:
        self._not_wired()

    async def list_delegations(
        self, ctx: Context, member_id: MemberId | None = None
    ) -> tuple[Delegation, ...]:
        self._not_wired()

    async def end_delegation(self, ctx: Context, delegation_id: DelegationId) -> None:
        self._not_wired()

    async def delegate_of(self, ctx: Context, member_id: MemberId, at: datetime) -> MemberId | None:
        self._not_wired()


class PostgresKillSwitch(Adapter, KillSwitchPort):
    """The stop-all switch in kill_switches, read on every outward action and failing closed.

    Engage, release and the lookup run. The list and the history still raise NotWired.
    """

    option_id = "approvals.kill_switch.postgres"

    async def engage(
        self,
        ctx: Context,
        scope: KillScope,
        reason: str,
        *,
        scope_id: UUID | None = None,
        action: str | None = None,
    ) -> KillSwitch:
        return await rule_sql.engage(
            self, ctx, scope, reason, scope_id=scope_id, action=action,
        )

    async def release(self, ctx: Context, switch_id: KillSwitchId, reason: str) -> KillSwitch:
        return await rule_sql.release(self, ctx, switch_id, reason)

    async def engaged_for(
        self,
        ctx: Context,
        *,
        workspace_id: WorkspaceId | None,
        account_id: ConnectedAccountId | None,
        action: str,
        autonomous: bool,
    ) -> KillSwitch | None:
        return await rule_sql.engaged_for(
            self, ctx, workspace_id=workspace_id, account_id=account_id, action=action,
            autonomous=autonomous,
        )

    async def list_switches(self, ctx: Context) -> tuple[KillSwitch, ...]:
        self._not_wired()

    async def history(self, ctx: Context, page: PageRequest) -> PageOf[KillSwitch]:
        self._not_wired()
