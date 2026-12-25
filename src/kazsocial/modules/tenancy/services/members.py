"""Members: invitations, joining, suspension and offboarding.

Suspending or removing a member writes an event (``member.removed`` and so on).
The identity module reacts by ending sessions and revoking keys, and the
channels module by unlinking chat identities: tenancy sits below both, so it
tells them through events instead of calling them (docs/08-modules.md).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused, not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, OrgUnitId, UserId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.tenancy.ports import RoleStore
from kazsocial.modules.events.ports import OutboxPort
from kazsocial.modules.tenancy.ports import (
    Invitation,
    InvitationId,
    InvitationKind,
    InvitationMail,
    InvitationRequest,
    InvitationStatus,
    JoinRequest,
    JoinRequestId,
    Member,
    MemberStatus,
    MemberStore,
)


class MemberService:
    """Brings people into the organisation and takes them out cleanly."""

    def __init__(
        self,
        members: MemberStore,
        roles: RoleStore,
        outbox: OutboxPort,
        mail: InvitationMail | None = None,
    ) -> None:
        self.mail = mail
        self.members = members
        self.roles = roles
        self.outbox = outbox

    async def invite_by_email(
        self,
        ctx: Context,
        email: str,
        role_keys: tuple[str, ...],
        workspace_id: WorkspaceId | None = None,
        message: str = "",
        *,
        locale: Locale | None = None,
    ) -> Invitation:
        """Email an invitation in the invitee's language; it works once and expires.

        A send that fails is raised and not tried again; the invitation stays
        and can be revoked.
        """
        if self.mail is None:
            raise ConfigError("No mail sender is set up. لم يُضبط مرسل البريد.")
        invitation, token = await self.members.create_invitation(
            ctx,
            InvitationRequest(
                kind=InvitationKind.EMAIL, role_keys=role_keys, email=email,
                workspace_id=workspace_id, message=message, locale=locale or ctx.locale,
            ),
            MemberId(ctx.actor.id),
        )
        await self.mail.invitation(str(invitation.email), token, locale or ctx.locale, message)
        return invitation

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
        """Send an emailed invitation again: a new link and expiry, and the old link stops.

        The new one is made first, so a refusal leaves the old one as it was. The note
        typed the first time is not stored and is not sent again.
        """
        if self.mail is None:
            raise ConfigError("No mail sender is set up. لم يُضبط مرسل البريد.")
        old = await self._invitation(ctx, invitation_id)
        if old.kind is not InvitationKind.EMAIL or old.status not in (
                InvitationStatus.PENDING, InvitationStatus.EXPIRED):
            raise PolicyRefused(
                "Only an emailed invitation that was not used or revoked is sent again. "
                "لا تُعاد إلا دعوة بالبريد لم تُستعمل ولم تُلغَ.",
                policy_id="tenancy.invitation.closed")
        fresh, token = await self.members.create_invitation(
            ctx,
            InvitationRequest(
                kind=InvitationKind.EMAIL, role_keys=old.role_keys, email=old.email,
                workspace_id=old.workspace_id, locale=ctx.locale),
            MemberId(ctx.actor.id),
        )
        if old.status is InvitationStatus.PENDING:
            await self.members.set_invitation_status(ctx, invitation_id, InvitationStatus.REVOKED)
        await self.mail.invitation(str(fresh.email), token, ctx.locale, "")
        return fresh

    async def _invitation(self, ctx: Context, invitation_id: InvitationId) -> Invitation:
        page = PageRequest(limit=200)
        while True:
            found = await self.members.list_invitations(ctx, page)
            for item in found.items:
                if item.id == invitation_id:
                    return item
            if not found.next_cursor:
                raise PolicyRefused(
                    "There is no such invitation. لا توجد هذه الدعوة.",
                    policy_id="tenancy.not_found")
            page = PageRequest(limit=200, cursor=found.next_cursor)

    async def change_member(
        self, ctx: Context, member_id: MemberId, changes: Mapping[str, object]
    ) -> Member:
        """A member's name or kind. The store asks ``member.manage`` and writes the line."""
        if set(changes) - {"display_name", "kind"}:
            raise ConfigError("Only the name and kind change here. يتغير هنا الاسم والنوع فقط.")
        return await self.members.update_member(ctx, member_id, changes)

    async def revoke_invitation(self, ctx: Context, invitation_id: InvitationId) -> None:
        """Revoke an invitation; its link stops working."""
        await self.members.set_invitation_status(ctx, invitation_id, InvitationStatus.REVOKED)

    async def accept_invitation(self, token: str, user_id: UserId) -> Member:
        """Accept an invitation. The token names the organisation, so this runs before one is bound.

        *user_id* is the signed-in person. Their address must be proved and,
        for an email invitation, be the invited one.
        """
        found = await self.members.find_invitation(token)
        if found is None:
            raise PolicyRefused(
                "That invitation cannot be used. لا يمكن استخدام هذه الدعوة.",
                policy_id="tenancy.not_found",
            )
        tenant, invitation = found
        ctx = Context(
            tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id="accept-invitation",
        )
        return await self.members.redeem_invitation(ctx, invitation.id, user_id)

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
        """Suspend a member. Their sessions end in the same transaction."""
        return await self.members.set_member_status(ctx, member_id, MemberStatus.SUSPENDED, reason)

    async def reactivate(self, ctx: Context, member_id: MemberId) -> Member:
        """Lift a member's suspension."""
        return await self.members.set_member_status(ctx, member_id, MemberStatus.ACTIVE, "reactivated")

    async def offboard(self, ctx: Context, member_id: MemberId, hand_over_to: MemberId | None) -> None:
        """Remove a member. Their grants, sessions and keys end in the same transaction.

        Handing over work is not built: naming someone is refused.
        """
        if hand_over_to is not None:
            raise ConfigError("Handing over work is not built yet. تسليم العمل غير مبني بعد.")
        await self.members.set_member_status(ctx, member_id, MemberStatus.REMOVED, "offboarded")

    async def set_unit(self, ctx: Context, member_id: MemberId, org_unit_id: OrgUnitId | None) -> Member:
        """Place a member in a unit of the tree."""
        not_wired("tenancy.members.org_unit")
