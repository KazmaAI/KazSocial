"""API keys, service accounts and workload identity."""

from __future__ import annotations

from datetime import datetime, timedelta

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, not_wired
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.tenancy.ports import (
    Principal,
    PrincipalKind,
    RoleStore,
    Scope,
    ScopeKind,
)
from kazsocial.modules.identity.ports import (
    ApiKey,
    ApiKeyId,
    ApiKeyKind,
    MachineAccessStore,
    ServiceAccount,
    ServiceAccountId,
    WorkloadIdentity,
)


def _ends(expires_at: datetime | None) -> datetime:
    if expires_at is None:
        raise ConfigError("A key has an end date. للمفتاح تاريخ انتهاء.")
    return expires_at


class MachineAccessService:
    """Gives programs access, scoped, rotated and revocable."""

    def __init__(self, machine: MachineAccessStore, roles: RoleStore) -> None:
        self.machine = machine
        self.roles = roles

    async def create_api_key(
        self,
        ctx: Context,
        name: str,
        scopes: frozenset[str],
        workspace_id: WorkspaceId | None = None,
        service_account_id: ServiceAccountId | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[ApiKey, str]:
        """A workspace's or a service account's key; the key is shown once."""
        if service_account_id is not None:
            kind = ApiKeyKind.SERVICE_ACCOUNT
        elif workspace_id is not None:
            kind = ApiKeyKind.WORKSPACE
        else:
            raise ConfigError(
                "Name a workspace or a service account. حدّد مساحة عمل أو حساب خدمة.")
        return await self.machine.create_api_key(
            ctx, name, kind, scopes, workspace_id=workspace_id,
            service_account_id=service_account_id, expires_at=_ends(expires_at))

    async def create_personal_key(
        self, ctx: Context, name: str, scopes: frozenset[str], expires_at: datetime | None = None
    ) -> tuple[ApiKey, str]:
        """A key that acts as the member who made it, never beyond their own permissions."""
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("api_key.own")
        return await self.machine.create_api_key(
            ctx, name, ApiKeyKind.PERSONAL, scopes, member_id=MemberId(ctx.actor.id),
            expires_at=_ends(expires_at))

    async def list_api_keys(self, ctx: Context, page: PageRequest) -> PageOf[ApiKey]:
        """Every key for who holds ``api_key.view``; otherwise one's own."""
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("api_key.view")
        me = Principal(PrincipalKind.MEMBER, ctx.actor.id)
        everything = await self.roles.may(ctx, me, "api_key.view", Scope(ScopeKind.TENANT))
        if not everything and not await self.roles.may(
            ctx, me, "api_key.own", Scope(ScopeKind.TENANT)
        ):
            raise NotPermitted("api_key.own")
        return await self.machine.list_api_keys(
            ctx, page, member_id=None if everything else MemberId(ctx.actor.id))

    async def change_api_key(
        self, ctx: Context, key_id: ApiKeyId, name: str, scopes: frozenset[str],
        expires_at: datetime,
    ) -> ApiKey:
        """Name, scopes and end date; never more than the changer holds."""
        return await self.machine.update_api_key(ctx, key_id, name, scopes, _ends(expires_at))

    async def rotate_api_key(self, ctx: Context, key_id: ApiKeyId, overlap: timedelta) -> tuple[ApiKey, str]:
        """Replace a key, keeping the old one valid for a short overlap."""
        return await self.machine.rotate_api_key(ctx, key_id, overlap)

    async def revoke_api_key(self, ctx: Context, key_id: ApiKeyId) -> None:
        """Revoke a key now."""
        await self.machine.revoke_api_key(ctx, key_id)

    async def expire_due_keys(self, ctx: Context) -> int:
        """Revoke keys past their end date and warn owners of keys about to end."""
        not_wired("identity.api_keys.expiry")

    async def create_service_account(
        self, ctx: Context, name: str, role_keys: tuple[str, ...]
    ) -> ServiceAccount:
        """A non-human account that holds roles, for integrations."""
        not_wired("identity.service_accounts")

    async def disable_service_account(self, ctx: Context, account_id: ServiceAccountId) -> ServiceAccount:
        """Disable a service account and all its keys."""
        not_wired("identity.service_accounts.disable")

    async def add_workload_identity(self, ctx: Context, identity: WorkloadIdentity) -> WorkloadIdentity:
        """Let CI or a cluster act as a service account with its own short-lived tokens, no stored key."""
        not_wired("identity.workload_identity")
