"""The one authorisation service every surface asks (docs/03-lessons.md, lesson 9).

It lives with the identity services. Permissions and built-in roles are
tenancy's (the ``authz.`` prefix). There is no ``kazsocial.authz`` package.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.tenancy.ports import (
    AccessDecision,
    AccessGovernancePort,
    AccessReview,
    Condition,
    ElevationRequest,
    FourEyesRule,
    GrantId,
    PolicyEnginePort,
    Principal,
    Role,
    RoleGrant,
    RoleId,
    RoleStore,
    Scope,
)


class AuthzService:
    """Decides, grants and governs access."""

    def __init__(self, roles: RoleStore, engine: PolicyEnginePort, governance: AccessGovernancePort) -> None:
        self.roles = roles
        self.engine = engine
        self.governance = governance

    async def check(
        self, ctx: Context, permission: str, scope: Scope, resource_id: UUID | None = None
    ) -> AccessDecision:
        """Whether the actor of *ctx* may do *permission* here, with step-up and four-eyes needs."""
        not_wired("authz.check")

    async def require(
        self, ctx: Context, permission: str, scope: Scope, resource_id: UUID | None = None
    ) -> None:
        """Refuse with ``NotPermitted`` unless the actor may; the refusal comes before anything is done."""
        not_wired("authz.check")

    async def effective_permissions(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        """Every permission a principal holds at a scope, for drawing pages and filling ``Context``."""
        not_wired("authz.effective_permissions")

    async def explain(
        self, ctx: Context, principal: Principal, permission: str, scope: Scope
    ) -> tuple[str, ...]:
        """Why a principal may or may not do something, for an administrator."""
        not_wired("authz.explain")

    async def create_custom_role(
        self, ctx: Context, key: str, title: Bilingual, permissions: frozenset[str]
    ) -> Role:
        """Make a role from catalogue permissions; never one the creator does not hold."""
        not_wired("authz.roles.custom")

    async def grant_role(
        self,
        ctx: Context,
        principal: Principal,
        role_id: RoleId,
        scope: Scope,
        conditions: tuple[Condition, ...] = (),
        expires_at: datetime | None = None,
    ) -> RoleGrant:
        """Give a role at a scope (the organisation, a unit, a workspace or one X account)."""
        not_wired("authz.grants")

    async def revoke_role(self, ctx: Context, grant_id: GrantId) -> None:
        """Take a grant back; the principal's sessions get the change at once."""
        not_wired("authz.grants")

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
