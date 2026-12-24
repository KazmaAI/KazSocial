"""API keys (as digests), service accounts and workload identities, in api_keys and service_accounts."""

from __future__ import annotations

from datetime import datetime, timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import (
    ApiKey,
    ApiKeyId,
    ApiKeyKind,
    MachineAccessStore,
    MachinePrincipal,
    ServiceAccount,
    ServiceAccountId,
    WorkloadIdentity,
    WorkloadIdentityId,
)


class PostgresMachineAccess(Adapter, MachineAccessStore):
    """API keys (as digests), service accounts and workload identities, in api_keys and service_accounts.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.store.machine_access"

    async def create_api_key(
        self,
        ctx: Context,
        name: str,
        kind: ApiKeyKind,
        scopes: frozenset[str],
        *,
        workspace_id: WorkspaceId | None = None,
        service_account_id: ServiceAccountId | None = None,
        member_id: MemberId | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[ApiKey, str]:
        self._not_wired()

    async def list_api_keys(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        member_id: MemberId | None = None,
        service_account_id: ServiceAccountId | None = None,
    ) -> PageOf[ApiKey]:
        self._not_wired()

    async def rotate_api_key(self, ctx: Context, key_id: ApiKeyId, overlap: timedelta) -> tuple[ApiKey, str]:
        self._not_wired()

    async def revoke_api_key(self, ctx: Context, key_id: ApiKeyId) -> None:
        self._not_wired()

    async def authenticate_api_key(self, presented: str) -> MachinePrincipal | None:
        self._not_wired()

    async def record_api_key_use(self, ctx: Context, key_id: ApiKeyId, ip: str) -> None:
        self._not_wired()

    async def create_service_account(self, ctx: Context, name: str, description: str = "") -> ServiceAccount:
        self._not_wired()

    async def list_service_accounts(self, ctx: Context, page: PageRequest) -> PageOf[ServiceAccount]:
        self._not_wired()

    async def set_service_account_disabled(
        self, ctx: Context, account_id: ServiceAccountId, disabled: bool
    ) -> ServiceAccount:
        self._not_wired()

    async def delete_service_account(self, ctx: Context, account_id: ServiceAccountId) -> None:
        self._not_wired()

    async def add_workload_identity(self, ctx: Context, identity: WorkloadIdentity) -> WorkloadIdentity:
        self._not_wired()

    async def remove_workload_identity(self, ctx: Context, identity_id: WorkloadIdentityId) -> None:
        self._not_wired()

    async def exchange_workload_token(self, token: str) -> MachinePrincipal | None:
        self._not_wired()
