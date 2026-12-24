"""Verified email domains and joining through them."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.tenancy.ports import (
    DomainCheck,
    DomainId,
    DomainStatus,
    DomainVerifierPort,
    JoinPolicy,
    TenantDomain,
    TenantStore,
)


class DomainService:
    """Proves domains and decides who joins through them."""

    def __init__(self, tenants: TenantStore, verifiers: Mapping[DomainCheck, DomainVerifierPort]) -> None:
        self.tenants = tenants
        self.verifiers = verifiers

    async def add_domain(self, ctx: Context, domain: str, check: DomainCheck) -> tuple[TenantDomain, str]:
        """Add a domain; return it and the proof to publish."""
        not_wired("tenancy.domains.add")

    async def verify_domain(self, ctx: Context, domain_id: DomainId) -> DomainStatus:
        """Look for the proof now. A domain another organisation verified first is refused."""
        not_wired("tenancy.domains.verify")

    async def reverify_all(self, ctx: Context) -> int:
        """Check every verified domain again; one whose proof is gone stops letting people join."""
        not_wired("tenancy.domains.reverify")

    async def set_join_policy(
        self, ctx: Context, domain_id: DomainId, policy: JoinPolicy, default_role_key: str
    ) -> TenantDomain:
        """Choose who may join through a domain, and with which role."""
        not_wired("tenancy.domains.join_policy")

    async def remove_domain(self, ctx: Context, domain_id: DomainId) -> None:
        """Remove a domain."""
        not_wired("tenancy.domains.remove")
