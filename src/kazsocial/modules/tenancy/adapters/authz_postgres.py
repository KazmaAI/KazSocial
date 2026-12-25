"""Postgres stores of the authorisation area: roles, grants and access governance."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId, new_id
from kazsocial.modules.tenancy.adapters.calls import acting_member, change, missing, read
from kazsocial.modules.tenancy.services.permissions import OPERATOR_PERMISSIONS, PERMISSIONS
from kazsocial.modules.tenancy.ports import (
    AccessGovernancePort,
    AccessReview,
    AccessReviewId,
    ElevationId,
    ElevationRequest,
    FourEyesRule,
    FourEyesRuleId,
    GrantId,
    Principal,
    PrincipalKind,
    Role,
    RoleGrant,
    RoleId,
    RoleStore,
    Scope,
    ScopeKind,
    SeparationRule,
    SeparationRuleId,
)
from kazsocial.kernel.base import Adapter

_KEY = re.compile(r"[a-z][a-z0-9_]{1,62}")
_ROLES = (
    "select r.id, r.key, r.name_en, r.name_ar, r.description_en, r.description_ar, r.builtin, "
    "coalesce(array_agg(p.permission) filter (where p.permission is not null), '{}') "
    "as permissions from roles r left join role_permissions p "
    "on p.tenant_id = r.tenant_id and p.role_id = r.id where r.tenant_id = %s "
)


def _known(permissions: frozenset[str]) -> None:
    """Refuse a permission outside the catalogue, or one only the operator holds."""
    if permissions - (frozenset(PERMISSIONS) - OPERATOR_PERMISSIONS):
        raise PolicyRefused(
            "An unknown permission, or one only the operator holds. "
            "صلاحية غير معروفة أو خاصة بمشغّل المنصّة.",
            policy_id="authz.permission",
        )


def _role(row: Mapping[str, object]) -> Role:
    described = row["description_en"] and row["description_ar"]
    return Role(
        id=RoleId(row["id"]), key=str(row["key"]),
        title=Bilingual(str(row["name_en"]), str(row["name_ar"])),
        permissions=frozenset(row["permissions"]), builtin=bool(row["builtin"]),
        description=(
            Bilingual(str(row["description_en"]), str(row["description_ar"]))
            if described else None
        ),
    )


async def _expect_role(session, ctx: Context, role_id: RoleId, version: datetime | None) -> None:
    """Under the access lock the change itself takes, so two changes take turns."""
    if version is None:
        return
    await session.execute("select kazsocial_access_lock(%s)", (ctx.tenant_id,))
    found = await session.fetch_value(
        "select updated_at from roles where tenant_id = %s and id = %s", (ctx.tenant_id, role_id))
    if found != version:
        raise PolicyRefused(
            "It changed since you read it. Read it again. تغيّر بعد أن قرأته. أعد قراءته.",
            policy_id="tenancy.version")


class PostgresRoleStore(Adapter, RoleStore):
    """Roles and grants, in roles, role_permissions and member_roles.

    A member_roles row is one grant: its principal (principal_kind with member_id,
    principal_id or directory_group), its scope (scope_kind, scope_id) and its
    conditions; a unique index refuses a duplicate grant.

    A grant is to a member, for the whole organisation or one workspace, with
    no condition: the database decides no other yet, so another is refused
    with ``NotWired``. A built-in role is never changed or deleted.
    """

    option_id = "authz.store.roles"

    async def list_roles(self, ctx: Context) -> tuple[Role, ...]:
        rows = await read(self, ctx, _ROLES + "group by r.id order by r.key", (ctx.tenant_id,))
        return tuple(_role(row) for row in rows)

    async def get_role(self, ctx: Context, role_id: RoleId) -> Role:
        rows = await read(
            self, ctx, _ROLES + "and r.id = %s group by r.id", (ctx.tenant_id, role_id))
        if not rows:
            raise missing()
        return _role(rows[0])

    async def role_by_key(self, ctx: Context, key: str) -> Role | None:
        rows = await read(
            self, ctx, _ROLES + "and r.key = %s group by r.id", (ctx.tenant_id, key))
        return _role(rows[0]) if rows else None

    async def create_role(
        self,
        ctx: Context,
        key: str,
        title: Bilingual,
        permissions: frozenset[str],
        *,
        description: Bilingual | None = None,
    ) -> Role:
        actor = acting_member(ctx, "role.manage")
        _known(permissions)
        if _KEY.fullmatch(key) is None or not permissions:
            raise ConfigError(
                "A role needs a key of a-z, 0-9 and _, and a permission. "
                "الدور يحتاج مفتاحًا من a-z و0-9 و_ وصلاحية."
            )
        role = RoleId(new_id())
        wanted = sorted(permissions)

        async def work(session):
            await session.execute(
                "select kazsocial_create_role(%s, %s, %s, %s, %s, %s, %s, %s, %s::text[], %s)",
                (
                    ctx.tenant_id, actor, role, key, title.en, title.ar,
                    None if description is None else description.en,
                    None if description is None else description.ar,
                    wanted, ctx.trace_id,
                ),
            )

        await change(self, ctx, "role.manage", work)
        return Role(
            id=role, key=key, title=title, permissions=frozenset(wanted),
            description=description,
        )

    async def update_role(
        self,
        ctx: Context,
        role_id: RoleId,
        *,
        title: Bilingual | None = None,
        permissions: frozenset[str] | None = None,
        description: Bilingual | None = None,
        version: datetime | None = None,
    ) -> Role:
        """By a member with ``role.manage`` who holds, for good, every
        permission added or taken away. ``None`` leaves a field as it is."""
        actor = acting_member(ctx, "role.manage")
        wanted = None
        if permissions is not None:
            _known(permissions)
            if not permissions:
                raise ConfigError("A role needs a permission. الدور يحتاج صلاحية.")
            wanted = sorted(permissions)

        async def work(session):
            await _expect_role(session, ctx, role_id, version)
            await session.execute(
                "select kazsocial_update_role(%s, %s, %s, %s, %s, %s, %s, %s::text[], %s)",
                (
                    ctx.tenant_id, actor, role_id,
                    None if title is None else title.en, None if title is None else title.ar,
                    None if description is None else description.en,
                    None if description is None else description.ar,
                    wanted, ctx.trace_id,
                ),
            )

        await change(self, ctx, "role.manage", work)
        return await self.get_role(ctx, role_id)

    async def role_version(self, ctx: Context, role_id: RoleId) -> datetime:
        acting_member(ctx, "role.view")
        rows = await read(
            self, ctx, "select updated_at from roles where tenant_id = %s and id = %s",
            (ctx.tenant_id, role_id))
        if not rows:
            raise missing()
        return rows[0]["updated_at"]

    async def delete_role(
        self, ctx: Context, role_id: RoleId, version: datetime | None = None,
    ) -> None:
        """A custom role that no grant, open invitation or rule names."""
        actor = acting_member(ctx, "role.manage")

        async def work(session):
            await _expect_role(session, ctx, role_id, version)
            await session.execute(
                "select kazsocial_delete_role(%s, %s, %s, %s)",
                (ctx.tenant_id, actor, role_id, ctx.trace_id),
            )

        await change(self, ctx, "role.manage", work)

    async def grant(self, ctx: Context, grant: RoleGrant) -> RoleGrant:
        actor = acting_member(ctx, "role.assign")
        if (
            grant.principal.kind is not PrincipalKind.MEMBER or grant.conditions
            or grant.scope.kind not in (ScopeKind.TENANT, ScopeKind.WORKSPACE)
        ):
            self._not_wired()
        if (grant.scope.kind is ScopeKind.TENANT) != (grant.scope.id is None):
            raise ConfigError("A workspace grant names a workspace. منح المساحة يسمي مساحة.")
        if grant.expires_at is not None and (
            grant.expires_at.tzinfo is None or grant.expires_at <= datetime.now(timezone.utc)
        ):
            raise ConfigError("A grant ends at a later time with a zone. ينتهي المنح في وقت لاحق.")

        async def work(session):
            await session.execute(
                "select kazsocial_grant_role(%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    ctx.tenant_id, actor, grant.id, grant.principal.id, grant.role_id,
                    grant.scope.kind.value, grant.scope.id, grant.expires_at, ctx.trace_id,
                ),
            )

        await change(self, ctx, "role.assign", work)
        return replace(grant, granted_by=MemberId(actor))

    async def revoke(self, ctx: Context, grant_id: GrantId) -> None:
        actor = acting_member(ctx, "role.assign")

        async def work(session):
            await session.execute(
                "select kazsocial_revoke_grant(%s, %s, %s, %s)",
                (ctx.tenant_id, actor, grant_id, ctx.trace_id),
            )

        await change(self, ctx, "role.assign", work)

    async def may(
        self, ctx: Context, principal: Principal, permission: str, scope: Scope
    ) -> bool:
        return permission in await self.permissions_of(ctx, principal, (permission,), scope)

    async def permissions_of(
        self, ctx: Context, principal: Principal, permissions: tuple[str, ...] | None,
        scope: Scope,
    ) -> frozenset[str]:
        """Judged by the database, so a right taken back counts at once. Members only."""
        if principal.kind is not PrincipalKind.MEMBER:
            self._not_wired()
        if scope.kind not in (ScopeKind.TENANT, ScopeKind.WORKSPACE):
            self._not_wired()
        workspace = scope.id if scope.kind is ScopeKind.WORKSPACE else None
        rows = await read(
            self, ctx,
            "select p from unnest(cast(%s as text[])) as p "
            "where kazsocial_member_may(%s, %s, p, cast(%s as uuid))",
            (list(PERMISSIONS if permissions is None else permissions),
             ctx.tenant_id, principal.id, workspace),
        )
        return frozenset(str(row["p"]) for row in rows)

    async def grants_of(self, ctx: Context, principal: Principal) -> tuple[RoleGrant, ...]:
        if principal.kind is not PrincipalKind.MEMBER:
            self._not_wired()
        rows = await read(
            self, ctx,
            "select id, role_id, scope_kind, scope_id, expires_at, granted_by from member_roles "
            "where tenant_id = %s and principal_kind = 'member' and member_id = %s order by id",
            (ctx.tenant_id, principal.id),
        )
        return tuple(
            RoleGrant(
                id=GrantId(row["id"]), principal=principal, role_id=RoleId(row["role_id"]),
                scope=Scope(ScopeKind(row["scope_kind"]), row["scope_id"]),
                expires_at=row["expires_at"], granted_by=row["granted_by"],
            )
            for row in rows
        )

    async def grants_on(self, ctx: Context, scope: Scope) -> tuple[RoleGrant, ...]:
        """The members' grants made at exactly this scope, expired ones included."""
        rows = await read(
            self, ctx,
            "select id, member_id, role_id, expires_at, granted_by from member_roles "
            "where tenant_id = %s and principal_kind = 'member' and scope_kind = %s "
            "and scope_id is not distinct from cast(%s as uuid) order by id",
            (ctx.tenant_id, scope.kind.value, scope.id),
        )
        return tuple(
            RoleGrant(
                id=GrantId(row["id"]),
                principal=Principal(PrincipalKind.MEMBER, row["member_id"]),
                role_id=RoleId(row["role_id"]), scope=scope,
                expires_at=row["expires_at"], granted_by=row["granted_by"],
            )
            for row in rows
        )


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
