"""Postgres stores of the tenancy area: organisations, their tree, workspaces, members, invitations and
settings."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, OrgUnitId, TenantId, UserId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.text import fold
from kazsocial.modules.tenancy.adapters.calls import (
    acting_member, change, database_of, missing, read,
)
from kazsocial.modules.tenancy.services.roles import BUILTIN_ROLES
from kazsocial.modules.tenancy.ports import (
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
    TenantKind,
    TenantRequest,
    TenantStatus,
    TenantStore,
    Workspace,
    WorkspaceStatus,
)

#: The database's kinds and statuses. A kind or status it cannot hold is refused.
_KINDS = {
    TenantKind.COMPANY: "company", TenantKind.GOVERNMENT: "government",
    TenantKind.NON_PROFIT: "nonprofit", TenantKind.INDIVIDUAL: "individual",
}
_STATUSES = {
    TenantStatus.ACTIVE: "active", TenantStatus.SUSPENDED: "suspended",
    TenantStatus.DELETION_SCHEDULED: "offboarding", TenantStatus.DELETED: "deleted",
}
_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
_MEMBER_COLUMNS = (
    "id, user_id, email, display_name, status, kind, org_unit_id, joined_at"
)


def _slug(name: str, fallback: str) -> str:
    found = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return found if len(found) > 1 else fallback


def _address(email: str) -> tuple[str, str]:
    """The address as given and as it is compared. The refusal does not repeat it."""
    given = email.strip()
    local, at, domain = given.rpartition("@")
    if not (local and at and domain) or any(part.isspace() for part in given):
        raise ConfigError("That is not an email address. هذا ليس عنوان بريد.")
    return given, fold(given)


def _member(row: Mapping[str, object]) -> Member:
    return Member(
        id=MemberId(row["id"]), user_id=UserId(row["user_id"]),
        email=str(row["email"] or ""), display_name=str(row["display_name"] or ""),
        status=MemberStatus(row["status"]), kind=MemberKind(row["kind"]),
        org_unit_id=row["org_unit_id"], joined_at=row["joined_at"],
    )


def _workspace(row: Mapping[str, object]) -> Workspace:
    return Workspace(
        id=WorkspaceId(row["id"]), name=str(row["name_en"]), name_ar=str(row["name_ar"]),
        org_unit_id=row["org_unit_id"], status=WorkspaceStatus(row["status"]),
    )


def _limit(page: PageRequest) -> int:
    return max(1, min(int(page.limit), 200))


def _cursor(page: PageRequest) -> UUID | None:
    if page.cursor is None:
        return None
    try:
        return UUID(page.cursor)
    except ValueError:
        raise ConfigError("That page cursor is not one. مؤشر الصفحة غير صالح.") from None


def _page(found: list, page: PageRequest) -> PageOf:
    items = tuple(found[: _limit(page)])
    more = len(found) > len(items)
    return PageOf(items=items, next_cursor=str(items[-1].id) if more else None)


class PostgresTenantStore(Adapter, TenantStore):
    """Many organisations in one database, each row limited to its tenant by row-level security.

    ``create_tenant`` and ``set_status`` are the operator's acts. Give the store
    that makes them the database owner's connection. Under any other role the
    database refuses, and that role reads only the organisation it is bound to.
    ``get_tenant`` works under either. The other methods raise ``NotWired``.
    """

    option_id = "tenancy.hosting.multi_tenant"

    @tenantless
    async def create_tenant(self, request: TenantRequest) -> Tenant:
        """The organisation, its built-in roles and its first member, who owns it.

        One transaction, so no organisation is left with nobody in charge. The
        person with ``owner_email`` is created when there is none. Only the
        database owner may call it.
        """
        if request.trial:
            self._not_wired()
        kind = _KINDS.get(request.kind)
        if kind is None:
            raise ConfigError("That kind of organisation is not stored. هذا النوع غير مدعوم.")
        name = request.name.strip()
        if not name:
            raise ConfigError("An organisation needs a name. الجهة تحتاج اسمًا.")
        tenant = TenantId(new_id())
        slug = request.slug if request.slug is not None else _slug(name, f"org-{tenant.hex[-12:]}")
        if _SLUG.fullmatch(slug) is None:
            raise ConfigError(
                "A short name is 2 to 63 of a-z, 0-9 and -. "
                "الاسم المختصر من 2 إلى 63 من a-z و0-9 و-."
            )
        email, folded = _address(request.owner_email)
        roles = json.dumps([
            {
                "key": role.key, "name_en": role.title.en, "name_ar": role.title.ar,
                "description_en": role.description.en, "description_ar": role.description.ar,
                "permissions": sorted(role.permissions),
            }
            for role in BUILTIN_ROLES if role.key != "operator"
        ], ensure_ascii=False)
        ctx = Context(
            tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id=f"create-{tenant}",
        )
        name_ar = request.name_ar.strip() or name
        region = request.data_region or "local"

        async def work(session):
            await session.execute(
                "select kazsocial_create_organisation(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "%s::jsonb, 'owner', %s)",
                (
                    tenant, slug, name, name_ar, kind, request.default_locale.value, region,
                    new_id(), email, folded, new_id(), roles, ctx.trace_id,
                ),
            )

        await change(self, ctx, "operator.tenants.manage", work)
        return Tenant(
            id=tenant, name=name, slug=slug, kind=request.kind, status=TenantStatus.ACTIVE,
            name_ar=name_ar, default_locale=request.default_locale, data_region=region,
        )

    async def list_tenants(self, page: PageRequest, status: TenantStatus | None = None) -> PageOf[Tenant]:
        self._not_wired()

    async def resolve_host(self, host: str) -> TenantId | None:
        self._not_wired()

    async def resolve_slug(self, slug: str) -> TenantId | None:
        self._not_wired()

    async def resolve_email_domain(self, domain: str) -> TenantId | None:
        self._not_wired()

    async def get_tenant(self, ctx: Context) -> Tenant:
        rows = await read(
            self, ctx,
            "select id, slug, name_en, name_ar, kind, status, default_locale, data_region "
            "from kazsocial_tenant_profile(%s)",
            (ctx.tenant_id,),
        )
        kinds = {value: key for key, value in _KINDS.items()}
        statuses = {value: key for key, value in _STATUSES.items()}
        if not rows or rows[0]["kind"] not in kinds:
            raise missing()
        row = rows[0]
        return Tenant(
            id=TenantId(row["id"]), name=str(row["name_en"]), slug=str(row["slug"]),
            kind=kinds[row["kind"]], status=statuses[row["status"]], name_ar=str(row["name_ar"]),
            default_locale=Locale(row["default_locale"]), data_region=str(row["data_region"]),
        )

    async def update_tenant(self, ctx: Context, changes: Mapping[str, object]) -> Tenant:
        self._not_wired()

    async def set_status(self, ctx: Context, status: TenantStatus, reason: str) -> Tenant:
        """Suspend or resume. The database owner only, audited. A suspended
        organisation's webhooks route nowhere, nothing is drafted or sent for
        it and its members can change nothing. Stored work waits."""
        if status is TenantStatus.TRIAL or status not in (
            TenantStatus.ACTIVE, TenantStatus.SUSPENDED,
        ):
            self._not_wired()

        async def work(session):
            await session.execute(
                "select kazsocial_set_tenant_status(%s, %s, %s, %s)",
                (ctx.tenant_id, status.value, reason, ctx.trace_id),
            )

        await change(self, ctx, "operator.tenants.manage", work)
        return await self.get_tenant(ctx)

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

    Workspaces are created, read and listed. The rest raises ``NotWired``.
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
        actor = acting_member(ctx, "workspace.create")
        name = name.strip()
        if not name:
            raise ConfigError("A workspace needs a name. مساحة العمل تحتاج اسمًا.")
        workspace = WorkspaceId(new_id())
        arabic = name_ar.strip() or name
        slug = _slug(name, f"workspace-{workspace.hex[-12:]}")

        async def work(session):
            await session.execute(
                "select kazsocial_create_workspace(%s, %s, %s, %s, %s, %s, %s, %s)",
                (ctx.tenant_id, actor, workspace, org_unit_id, slug, name, arabic, ctx.trace_id),
            )

        await change(self, ctx, "workspace.create", work)
        return Workspace(id=workspace, name=name, name_ar=arabic, org_unit_id=org_unit_id)

    async def get_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        rows = await read(
            self, ctx,
            "select id, name_en, name_ar, org_unit_id, status from workspaces "
            "where tenant_id = %s and id = %s",
            (ctx.tenant_id, workspace_id),
        )
        if not rows:
            raise missing()
        return _workspace(rows[0])

    async def list_workspaces(
        self, ctx: Context, page: PageRequest, *, org_unit_id: OrgUnitId | None = None, archived: bool = False
    ) -> PageOf[Workspace]:
        after = _cursor(page)
        rows = await read(
            self, ctx,
            "select id, name_en, name_ar, org_unit_id, status from workspaces "
            "where tenant_id = %s and (%s or status <> 'archived') "
            "and (cast(%s as uuid) is null or org_unit_id = cast(%s as uuid)) "
            "and (cast(%s as uuid) is null or id > cast(%s as uuid)) order by id limit %s",
            (
                ctx.tenant_id, archived, org_unit_id, org_unit_id, after, after,
                _limit(page) + 1,
            ),
        )
        return _page([_workspace(row) for row in rows], page)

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

    Members are added, read, listed, suspended, reactivated and removed, each
    change by a member who holds the permission, and audited. The invitations
    and join requests raise ``NotWired``.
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
        actor = acting_member(ctx, "member.invite")
        address, _ = _address(email)

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_add_member(%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    ctx.tenant_id, actor, new_id(), user_id, address, display_name, kind.value,
                    org_unit_id, ctx.trace_id,
                ),
            )

        member = await change(self, ctx, "member.invite", work)
        return await self.get_member(ctx, MemberId(member))

    async def get_member(self, ctx: Context, member_id: MemberId) -> Member:
        rows = await read(
            self, ctx,
            f"select {_MEMBER_COLUMNS} from members where tenant_id = %s and id = %s",
            (ctx.tenant_id, member_id),
        )
        if not rows:
            raise missing()
        return _member(rows[0])

    async def member_for_user(self, ctx: Context, user_id: UserId) -> Member | None:
        rows = await read(
            self, ctx,
            f"select {_MEMBER_COLUMNS} from members where tenant_id = %s and user_id = %s",
            (ctx.tenant_id, user_id),
        )
        return _member(rows[0]) if rows else None

    async def list_members(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        workspace_id: WorkspaceId | None = None,
        query: str | None = None,
        status: MemberStatus | None = None,
    ) -> PageOf[Member]:
        """A workspace's members hold a role there or for the whole organisation.

        *query* is matched in the folded name and address, in the process:
        SQL cannot fold text the one way.
        """
        after = _cursor(page)
        wanted = None if status is None else status.value
        rows = await read(
            self, ctx,
            f"select {_MEMBER_COLUMNS} from members m where tenant_id = %s "
            "and (cast(%s as text) is null or status = cast(%s as text)) "
            "and (cast(%s as uuid) is null or id > cast(%s as uuid)) "
            "and (cast(%s as uuid) is null or exists (select 1 from member_roles g "
            "where g.tenant_id = m.tenant_id and g.member_id = m.id and (g.scope_kind = 'tenant' "
            "or (g.scope_kind = 'workspace' and g.scope_id = cast(%s as uuid))))) "
            "order by id",
            (ctx.tenant_id, wanted, wanted, after, after, workspace_id, workspace_id),
        )
        found = [_member(row) for row in rows]
        if query:
            needle = fold(query)
            found = [m for m in found if needle in fold(f"{m.display_name} {m.email}")]
        return _page(found, page)

    async def update_member(self, ctx: Context, member_id: MemberId, changes: Mapping[str, object]) -> Member:
        self._not_wired()

    async def set_member_status(
        self, ctx: Context, member_id: MemberId, status: MemberStatus, reason: str
    ) -> Member:
        """Suspend, reactivate or remove. Removal takes every grant.

        A suspended member holds nothing from that moment. The last active
        administrator cannot be suspended or removed.
        """
        permission = "member.remove" if status is MemberStatus.REMOVED else "member.manage"
        actor = acting_member(ctx, permission)
        if status is MemberStatus.INVITED:
            self._not_wired()

        async def work(session):
            await session.execute(
                "select kazsocial_set_member_status(%s, %s, %s, %s, %s, %s)",
                (ctx.tenant_id, actor, member_id, status.value, reason, ctx.trace_id),
            )

        await change(self, ctx, permission, work)
        return await self.get_member(ctx, member_id)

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
                "select kazsocial_change_tenant_setting(%s, %s, %s, %s::jsonb, %s)",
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
