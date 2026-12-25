"""The one authorisation service every surface asks (docs/03-lessons.md, lesson 9).

It lives with the identity services. Permissions and built-in roles are
tenancy's (the ``authz.`` prefix). There is no ``kazsocial.authz`` package.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.tenancy.ports import (
    PERMISSIONS,
    AccessDecision,
    AccessGovernancePort,
    AccessReview,
    Condition,
    Effect,
    ElevationRequest,
    FourEyesRule,
    GrantId,
    PolicyEnginePort,
    Principal,
    PrincipalKind,
    Role,
    RoleGrant,
    RoleId,
    RoleStore,
    Scope,
    ScopeKind,
)

_EVERYWHERE = Scope(ScopeKind.TENANT)


def _me(ctx: Context, permission: str) -> Principal:
    """Only a member is judged; a key or a program is refused here."""
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise NotPermitted(permission)
    return Principal(PrincipalKind.MEMBER, ctx.actor.id)


def _named(version: datetime | None) -> datetime:
    if version is None:
        raise RefusedBeforeEffect(
            "Name the version you are changing. حدّد الإصدار الذي تغيّره.", reason="version")
    return version


class AuthzService:
    """Decides, grants and governs access."""

    def __init__(self, roles: RoleStore, engine: PolicyEnginePort, governance: AccessGovernancePort) -> None:
        self.roles = roles
        self.engine = engine
        self.governance = governance

    async def check(
        self, ctx: Context, permission: str, scope: Scope, resource_id: UUID | None = None
    ) -> AccessDecision:
        """Whether the actor of *ctx* may do *permission* here."""
        if await self.roles.may(ctx, _me(ctx, permission), permission, scope):
            return AccessDecision(Effect.ALLOW, "A role grants it. يمنحه دور.")
        return AccessDecision(Effect.DENY, "No role grants it. لا يمنحه أي دور.")

    async def require(
        self, ctx: Context, permission: str, scope: Scope, resource_id: UUID | None = None
    ) -> None:
        """Refuse with ``NotPermitted`` unless the actor may; the refusal comes before anything is done."""
        if not await self.roles.may(ctx, _me(ctx, permission), permission, scope):
            raise NotPermitted(permission)

    async def effective_permissions(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        """Every permission a principal holds at a scope, for drawing pages and filling ``Context``."""
        await self._may_see(ctx, principal)
        return await self.roles.permissions_of(
            ctx, principal, tuple(PERMISSIONS), scope)

    async def _may_see(self, ctx: Context, principal: Principal) -> None:
        me = _me(ctx, "role.view")
        if principal != me and not await self.roles.may(ctx, me, "role.view", _EVERYWHERE):
            raise NotPermitted("role.view")

    async def explain(
        self, ctx: Context, principal: Principal, permission: str, scope: Scope
    ) -> tuple[str, ...]:
        """Why a principal may or may not do something, in English and Arabic."""
        await self._may_see(ctx, principal)
        allowed = await self.roles.may(ctx, principal, permission, scope)
        lines = [
            f"Allowed: {permission}. / مسموح: {permission}." if allowed
            else f"Not allowed: {permission}. / غير مسموح: {permission}."
        ]
        roles = {role.id: role for role in await self.roles.list_roles(ctx)}
        now = datetime.now(timezone.utc)
        for grant in await self.roles.grants_of(ctx, principal):
            role = roles.get(grant.role_id)
            if role is None or permission not in role.permissions:
                continue
            name = role.title
            if grant.expires_at is not None and grant.expires_at <= now:
                lines.append(f"The role {name.en} ended. / انتهى الدور {name.ar}.")
            elif grant.scope.kind is ScopeKind.TENANT or grant.scope == scope:
                lines.append(
                    f"The role {name.en} holds it here. / الدور {name.ar} يمنحها هنا.")
            else:
                lines.append(
                    f"The role {name.en} holds it only elsewhere. / "
                    f"الدور {name.ar} يمنحها في مكان آخر فقط.")
        if len(lines) == 1:
            lines.append("No role of theirs holds it. / لا يحمل أي دور له هذه الصلاحية.")
        elif not allowed:
            lines.append(
                "An inactive member or organisation may do nothing. / "
                "العضو أو الجهة غير النشطة لا تفعل شيئًا.")
        return tuple(lines)

    async def create_custom_role(
        self, ctx: Context, key: str, title: Bilingual, permissions: frozenset[str]
    ) -> Role:
        """Make a role from catalogue permissions; never one the creator does not hold."""
        return await self.roles.create_role(ctx, key, title, permissions)

    async def role_version(self, ctx: Context, role_id: RoleId) -> datetime:
        """The version a change of this role names."""
        return await self.roles.role_version(ctx, role_id)

    async def update_custom_role(
        self, ctx: Context, role_id: RoleId, version: datetime, *, title: Bilingual | None = None,
        permissions: frozenset[str] | None = None, description: Bilingual | None = None,
    ) -> None:
        """Rename an own role or change its permissions; only rights the actor holds."""
        await self.roles.update_role(
            ctx, role_id, title=title, permissions=permissions, description=description,
            version=_named(version))

    async def delete_custom_role(self, ctx: Context, role_id: RoleId, version: datetime) -> None:
        """Delete an own role that nobody holds and no rule names."""
        await self.roles.delete_role(ctx, role_id, _named(version))

    async def grant_role(
        self,
        ctx: Context,
        principal: Principal,
        role_id: RoleId,
        scope: Scope,
        conditions: tuple[Condition, ...] = (),
        expires_at: datetime | None = None,
    ) -> RoleGrant:
        """Give a role to a member for the organisation or one workspace; never more than one holds."""
        return await self.roles.grant(ctx, RoleGrant(
            id=GrantId(new_id()), principal=principal, role_id=role_id, scope=scope,
            conditions=conditions, expires_at=expires_at))

    async def revoke_role(self, ctx: Context, grant_id: GrantId) -> None:
        """Take a grant back. Every check reads the database, so it counts at once."""
        await self.roles.revoke(ctx, grant_id)

    async def four_eyes_needed(self, ctx: Context, permission: str, scope: Scope) -> FourEyesRule | None:
        """The four-eyes rule an action falls under, if any."""
        not_wired("authz.four_eyes")

    async def check_separation(self, ctx: Context, principal: Principal) -> tuple[str, ...]:
        """The separation-of-duties rules a principal's roles would break."""
        not_wired("authz.separation_of_duties")

    async def start_access_review(self, ctx: Context, scope: Scope, due_at: datetime) -> AccessReview:
        """Ask reviewers to confirm every grant at a scope is still needed."""
        not_wired("authz.access_review")

    async def request_elevation(
        self, ctx: Context, role_id: RoleId, scope: Scope, minutes: int, reason: str
    ) -> ElevationRequest:
        """Ask for a role for a short time; someone else approves it."""
        not_wired("authz.elevation")
