"""Postgres stores of the authorisation area: roles, grants and access governance."""

from __future__ import annotations

from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual
from kazmax.modules.tenancy.ports import (
    AccessGovernancePort,
    AccessReview,
    AccessReviewId,
    ElevationId,
    ElevationRequest,
    FourEyesRule,
    FourEyesRuleId,
    GrantId,
    Principal,
    Role,
    RoleGrant,
    RoleId,
    RoleStore,
    Scope,
    SeparationRule,
    SeparationRuleId,
)
from kazmax.kernel.base import Adapter


class PostgresRoleStore(Adapter, RoleStore):
    """Roles and grants, in roles, role_permissions and member_roles.

    A member_roles row is one grant: its principal (principal_kind with member_id,
    principal_id or directory_group), its scope (scope_kind, scope_id) and its
    conditions; a unique index refuses a duplicate grant.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.store.roles"

    async def list_roles(self, ctx: Context) -> tuple[Role, ...]:
        self._not_wired()

    async def get_role(self, ctx: Context, role_id: RoleId) -> Role:
        self._not_wired()

    async def role_by_key(self, ctx: Context, key: str) -> Role | None:
        self._not_wired()

    async def create_role(
        self,
        ctx: Context,
        key: str,
        title: Bilingual,
        permissions: frozenset[str],
        *,
        description: Bilingual | None = None,
    ) -> Role:
        self._not_wired()

    async def update_role(
        self,
        ctx: Context,
        role_id: RoleId,
        *,
        title: Bilingual | None = None,
        permissions: frozenset[str] | None = None,
        description: Bilingual | None = None,
    ) -> Role:
        self._not_wired()

    async def delete_role(self, ctx: Context, role_id: RoleId) -> None:
        self._not_wired()

    async def grant(self, ctx: Context, grant: RoleGrant) -> RoleGrant:
        self._not_wired()

    async def revoke(self, ctx: Context, grant_id: GrantId) -> None:
        self._not_wired()

    async def grants_of(self, ctx: Context, principal: Principal) -> tuple[RoleGrant, ...]:
        self._not_wired()

    async def grants_on(self, ctx: Context, scope: Scope) -> tuple[RoleGrant, ...]:
        self._not_wired()


class PostgresAccessGovernance(Adapter, AccessGovernancePort):
    """Four-eyes and separation-of-duties rules, access reviews and elevations.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.store.governance"

    async def list_four_eyes_rules(self, ctx: Context) -> tuple[FourEyesRule, ...]:
        self._not_wired()

    async def save_four_eyes_rule(self, ctx: Context, rule: FourEyesRule) -> FourEyesRule:
        self._not_wired()

    async def delete_four_eyes_rule(self, ctx: Context, rule_id: FourEyesRuleId) -> None:
        self._not_wired()

    async def list_separation_rules(self, ctx: Context) -> tuple[SeparationRule, ...]:
        self._not_wired()

    async def save_separation_rule(self, ctx: Context, rule: SeparationRule) -> SeparationRule:
        self._not_wired()

    async def delete_separation_rule(self, ctx: Context, rule_id: SeparationRuleId) -> None:
        self._not_wired()

    async def separation_conflicts(self, ctx: Context, principal: Principal) -> tuple[str, ...]:
        self._not_wired()

    async def start_review(self, ctx: Context, scope: Scope, due_at: datetime) -> AccessReview:
        self._not_wired()

    async def review_items(self, ctx: Context, review_id: AccessReviewId) -> tuple[RoleGrant, ...]:
        self._not_wired()

    async def decide_review_item(
        self, ctx: Context, review_id: AccessReviewId, grant_id: GrantId, keep: bool, note: str
    ) -> None:
        self._not_wired()

    async def close_review(self, ctx: Context, review_id: AccessReviewId) -> AccessReview:
        self._not_wired()

    async def request_elevation(self, ctx: Context, request: ElevationRequest) -> ElevationRequest:
        self._not_wired()

    async def decide_elevation(
        self, ctx: Context, elevation_id: ElevationId, approve: bool
    ) -> ElevationRequest:
        self._not_wired()

    async def active_elevations(self, ctx: Context) -> tuple[ElevationRequest, ...]:
        self._not_wired()
