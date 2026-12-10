"""Members: invitations, joining, suspension and offboarding."""

from __future__ import annotations

from datetime import timedelta

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import MemberId, OrgUnitId, UserId, WorkspaceId
from kazmax.ports.authz import RoleStore
from kazmax.ports.channels import ChannelLinkStore
from kazmax.ports.identity import MachineAccessStore, SessionStore
from kazmax.ports.tenancy import (
    Invitation,
    InvitationId,
    InvitationRequest,
    JoinRequest,
    JoinRequestId,
    Member,
    MemberStore,
)


class MemberService:
    """Brings people into the organisation and takes them out cleanly."""

    def __init__(
        self,
        members: MemberStore,
        roles: RoleStore,
        sessions: SessionStore,
        machine: MachineAccessStore,
        links: ChannelLinkStore,
    ) -> None:
        self.members = members
        self.roles = roles
        self.sessions = sessions
        self.machine = machine
        self.links = links

    async def invite_by_email(
        self,
        ctx: Context,
        email: str,
        role_keys: tuple[str, ...],
        workspace_id: WorkspaceId | None = None,
        message: str = "",
    ) -> Invitation:
        """Email an invitation in the invitee's language; it works once and expires."""
        not_wired("tenancy.invitations.email")

    async def create_invite_link(
        self, ctx: Context, role_keys: tuple[str, ...], valid_for: timedelta, max_uses: int = 1
    ) -> tuple[Invitation, str]:
        """A shareable link, shown once, with a use limit and an expiry."""
        not_wired("tenancy.invitations.link")

    async def bulk_invite(
        self, ctx: Context, requests: tuple[InvitationRequest, ...]
    ) -> tuple[Invitation, ...]:
        """Invite many people at once (from a spreadsheet or a directory search)."""
        not_wired("tenancy.invitations.bulk")

    async def resend_invitation(self, ctx: Context, invitation_id: InvitationId) -> Invitation:
        """Send an invitation again with a fresh expiry."""
        not_wired("tenancy.invitations.resend")

    async def revoke_invitation(self, ctx: Context, invitation_id: InvitationId) -> None:
        """Revoke an invitation; its link stops working."""
        not_wired("tenancy.invitations.revoke")

    async def accept_invitation(self, token: str, user_id: UserId) -> Member:
        """Accept an invitation. The token names the organisation, so this runs before one is bound."""
        not_wired("tenancy.invitations.accept")

    async def request_to_join(self, ctx: Context, user_id: UserId, email: str) -> JoinRequest:
        """Ask to join through a verified domain whose policy is "request"."""
        not_wired("tenancy.join_requests.create")

    async def decide_join_request(self, ctx: Context, request_id: JoinRequestId, accept: bool) -> JoinRequest:
        """Accept or decline a join request."""
        not_wired("tenancy.join_requests.decide")

    async def join_by_domain(self, ctx: Context, user_id: UserId, email: str) -> Member:
        """Join automatically through a verified domain, with the domain's default role."""
        not_wired("tenancy.domains.auto_join")

    async def suspend(self, ctx: Context, member_id: MemberId, reason: str) -> Member:
        """Suspend a member: their sessions end and their cards go to others."""
        not_wired("tenancy.members.suspend")

    async def reactivate(self, ctx: Context, member_id: MemberId) -> Member:
        """Lift a member's suspension."""
        not_wired("tenancy.members.reactivate")

    async def offboard(self, ctx: Context, member_id: MemberId, hand_over_to: MemberId | None) -> None:
        """Remove a member: end their sessions, revoke their keys and chat links, hand over their work."""
        not_wired("tenancy.members.offboard")

    async def set_unit(self, ctx: Context, member_id: MemberId, org_unit_id: OrgUnitId | None) -> Member:
        """Place a member in a unit of the tree."""
        not_wired("tenancy.members.org_unit")
