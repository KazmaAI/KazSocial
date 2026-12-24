"""API keys, service accounts and workload identity."""

from __future__ import annotations

from datetime import datetime, timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.tenancy.ports import RoleStore
from kazsocial.modules.identity.ports import (
    ApiKey,
    ApiKeyId,
    MachineAccessStore,
    ServiceAccount,
    ServiceAccountId,
    WorkloadIdentity,
)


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
        """An organisation or service-account key with scopes; the key is shown once."""
        not_wired("identity.api_keys")

    async def create_personal_key(
        self, ctx: Context, name: str, scopes: frozenset[str], expires_at: datetime | None = None
    ) -> tuple[ApiKey, str]:
        """A key that acts as the member who made it, never beyond their own permissions."""
        not_wired("identity.api_keys.personal")

    async def rotate_api_key(self, ctx: Context, key_id: ApiKeyId, overlap: timedelta) -> tuple[ApiKey, str]:
        """Replace a key, keeping the old one valid for a short overlap."""
        not_wired("identity.api_keys.rotate")

    async def revoke_api_key(self, ctx: Context, key_id: ApiKeyId) -> None:
        """Revoke a key now."""
        not_wired("identity.api_keys.revoke")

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
