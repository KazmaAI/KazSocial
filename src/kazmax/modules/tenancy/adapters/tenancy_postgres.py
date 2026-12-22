"""Postgres stores of the tenancy area: organisations, their tree, workspaces, members, invitations and
settings."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from kazmax.kernel.context import ActorKind, Context
from kazmax.kernel.errors import ConfigError, NotPermitted
from kazmax.kernel.ids import MemberId, OrgUnitId, TenantId, UserId, WorkspaceId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.kernel.base import Adapter
from kazmax.modules.tenancy.ports import (
    DomainCheck,
    DomainId,
    DomainStatus,
    Invitation,
    InvitationId,
    InvitationRequest,
    InvitationStatus,
    JoinPolicy,
    JoinRequest,
    JoinRequestId,
    Member,
    MemberKind,
    MemberPreferences,
    MemberStatus,
    MemberStore,
    OrgStore,
    OrgUnit,
    OrgUnitKind,
    SettingScope,
    SettingsStore,
    Tenant,
    TenantDomain,
    TenantRequest,
    TenantStatus,
    TenantStore,
    Workspace,
)


class PostgresTenantStore(Adapter, TenantStore):
    """Many organisations in one database, each row limited to its tenant by row-level security.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.hosting.multi_tenant"

    async def create_tenant(self, request: TenantRequest) -> Tenant:
        self._not_wired()

    async def list_tenants(self, page: PageRequest, status: TenantStatus | None = None) -> PageOf[Tenant]:
        self._not_wired()

    async def resolve_host(self, host: str) -> TenantId | None:
        self._not_wired()

    async def resolve_slug(self, slug: str) -> TenantId | None:
        self._not_wired()

    async def resolve_email_domain(self, domain: str) -> TenantId | None:
        self._not_wired()

    async def get_tenant(self, ctx: Context) -> Tenant:
        self._not_wired()

    async def update_tenant(self, ctx: Context, changes: Mapping[str, object]) -> Tenant:
        self._not_wired()

    async def set_status(self, ctx: Context, status: TenantStatus, reason: str) -> Tenant:
        self._not_wired()

    async def schedule_deletion(self, ctx: Context, due_at: datetime) -> Tenant:
        self._not_wired()

    async def cancel_deletion(self, ctx: Context) -> Tenant:
        self._not_wired()

    async def purge(self, ctx: Context) -> None:
        self._not_wired()

    async def add_domain(self, ctx: Context, domain: str, check: DomainCheck) -> TenantDomain:
        self._not_wired()

    async def list_domains(self, ctx: Context) -> tuple[TenantDomain, ...]:
        self._not_wired()

    async def update_domain(
        self,
        ctx: Context,
        domain_id: DomainId,
        *,
        status: DomainStatus | None = None,
        join_policy: JoinPolicy | None = None,
        default_role_key: str | None = None,
    ) -> TenantDomain:
        self._not_wired()

    async def remove_domain(self, ctx: Context, domain_id: DomainId) -> None:
        self._not_wired()


class PostgresOrgStore(Adapter, OrgStore):
    """The organisation's unit tree and workspaces, in org_units and workspaces.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.store.org"

    async def create_org_unit(
        self,
        ctx: Context,
        name: str,
        kind: OrgUnitKind,
        *,
        parent_id: OrgUnitId | None = None,
        name_ar: str = "",
        code: str = "",
    ) -> OrgUnit:
        self._not_wired()

    async def update_org_unit(
        self, ctx: Context, unit_id: OrgUnitId, changes: Mapping[str, object]
    ) -> OrgUnit:
        self._not_wired()

    async def move_org_unit(self, ctx: Context, unit_id: OrgUnitId, parent_id: OrgUnitId | None) -> OrgUnit:
        self._not_wired()

    async def delete_org_unit(self, ctx: Context, unit_id: OrgUnitId) -> None:
        self._not_wired()

    async def org_tree(self, ctx: Context) -> tuple[OrgUnit, ...]:
        self._not_wired()

    async def create_workspace(
        self, ctx: Context, name: str, *, org_unit_id: OrgUnitId | None = None, name_ar: str = ""
    ) -> Workspace:
        self._not_wired()

    async def get_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        self._not_wired()

    async def list_workspaces(
        self, ctx: Context, page: PageRequest, *, org_unit_id: OrgUnitId | None = None, archived: bool = False
    ) -> PageOf[Workspace]:
        self._not_wired()

    async def update_workspace(
        self, ctx: Context, workspace_id: WorkspaceId, changes: Mapping[str, object]
    ) -> Workspace:
        self._not_wired()

    async def set_archived(self, ctx: Context, workspace_id: WorkspaceId, archived: bool) -> Workspace:
        self._not_wired()

    async def delete_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> None:
        self._not_wired()


class PostgresMemberStore(Adapter, MemberStore):
    """Members, invitations (token digests only) and join requests, in members and invitations.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.store.members"

    async def add_member(
        self,
        ctx: Context,
        user_id: UserId,
        *,
        email: str,
        display_name: str,
        kind: MemberKind = MemberKind.STAFF,
        org_unit_id: OrgUnitId | None = None,
    ) -> Member:
        self._not_wired()

    async def get_member(self, ctx: Context, member_id: MemberId) -> Member:
        self._not_wired()

    async def member_for_user(self, ctx: Context, user_id: UserId) -> Member | None:
        self._not_wired()

    async def list_members(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        workspace_id: WorkspaceId | None = None,
        query: str | None = None,
        status: MemberStatus | None = None,
    ) -> PageOf[Member]:
        self._not_wired()

    async def update_member(self, ctx: Context, member_id: MemberId, changes: Mapping[str, object]) -> Member:
        self._not_wired()

    async def set_member_status(
        self, ctx: Context, member_id: MemberId, status: MemberStatus, reason: str
    ) -> Member:
        self._not_wired()

    async def create_invitation(
        self, ctx: Context, request: InvitationRequest, invited_by: MemberId
    ) -> tuple[Invitation, str]:
        self._not_wired()

    async def list_invitations(
        self, ctx: Context, page: PageRequest, *, status: InvitationStatus | None = None
    ) -> PageOf[Invitation]:
        self._not_wired()

    async def set_invitation_status(
        self, ctx: Context, invitation_id: InvitationId, status: InvitationStatus
    ) -> Invitation:
        self._not_wired()

    async def find_invitation(self, token: str) -> tuple[TenantId, Invitation] | None:
        self._not_wired()

    async def redeem_invitation(self, ctx: Context, invitation_id: InvitationId, user_id: UserId) -> Member:
        self._not_wired()

    async def create_join_request(
        self, ctx: Context, user_id: UserId, email: str, domain: str
    ) -> JoinRequest:
        self._not_wired()

    async def list_join_requests(self, ctx: Context, page: PageRequest) -> PageOf[JoinRequest]:
        self._not_wired()

    async def decide_join_request(
        self, ctx: Context, request_id: JoinRequestId, accept: bool, decided_by: MemberId
    ) -> JoinRequest:
        self._not_wired()


class PostgresSettingsStore(Adapter, SettingsStore):
    """Settings and preferences, in tenant_settings, workspace_settings and member_preferences.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.store.settings"

    async def get_settings(
        self, ctx: Context, scope: SettingScope, scope_id: UUID | None = None
    ) -> Mapping[str, object]:
        self._not_wired()

    async def set_setting(
        self, ctx: Context, scope: SettingScope, key: str, value: object, scope_id: UUID | None = None
    ) -> None:
        """One organisation setting, by a member who holds ``settings.manage``. Audited.

        The caller has checked that the id is declared and the value fits it:
        ``profiles.settings.change`` is that caller. A workspace's settings are
        not wired.
        """
        if scope is not SettingScope.TENANT or scope_id is not None:
            self._not_wired()
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("settings.manage")
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The settings have no database. الإعدادات بلا قاعدة بيانات.")
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)

        async def work(session):
            await session.execute(
                "select kazmax_change_tenant_setting(%s, %s, %s, %s::jsonb, %s)",
                (ctx.tenant_id, ctx.actor.id, key, encoded, ctx.trace_id),
            )

        try:
            await database.transaction(ctx, work)
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "42501":
                raise NotPermitted("settings.manage") from None
            raise

    async def reset_setting(
        self, ctx: Context, scope: SettingScope, key: str, scope_id: UUID | None = None
    ) -> None:
        self._not_wired()

    async def get_preferences(self, ctx: Context, member_id: MemberId) -> MemberPreferences:
        self._not_wired()

    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: MemberPreferences
    ) -> None:
        self._not_wired()
