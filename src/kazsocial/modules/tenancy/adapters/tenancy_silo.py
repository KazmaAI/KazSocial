"""Many organisations, each in its own database: a catalogue maps each tenant to its database, for bodies
that may share nothing."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tenancy.ports import (
    DomainCheck,
    DomainId,
    DomainStatus,
    JoinPolicy,
    Tenant,
    TenantDomain,
    TenantRequest,
    TenantStatus,
    TenantStore,
)


class SiloTenantStore(Adapter, TenantStore):
    """Many organisations, each in its own database: a catalogue maps each tenant to its database, for bodies
    that may share nothing.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.hosting.silo"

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
