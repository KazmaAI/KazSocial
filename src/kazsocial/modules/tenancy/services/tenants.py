"""The life of an organisation: provisioning, profile, suspension, deletion and export."""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.tenancy.ports import RoleStore
from kazsocial.modules.tenancy.ports import (
    FeatureFlagPort,
    MemberStore,
    OrgStore,
    SettingsStore,
    Tenant,
    TenantRequest,
    TenantStore,
)


class TenantService:
    """Creates organisations and carries them through their life."""

    def __init__(
        self,
        tenants: TenantStore,
        orgs: OrgStore,
        members: MemberStore,
        roles: RoleStore,
        settings: SettingsStore,
        flags: FeatureFlagPort,
    ) -> None:
        self.tenants = tenants
        self.orgs = orgs
        self.members = members
        self.roles = roles
        self.settings = settings
        self.flags = flags

    async def provision(self, request: TenantRequest) -> Tenant:
        """Create an organisation with its built-in roles and its owner, who then
        sets a password through a reset link.

        It runs before the organisation exists, so it takes no context. The
        database allows it only over the database owner's connection, so give
        this service that tenant store.
        """
        return await self.tenants.create_tenant(request)

    async def apply_kind_defaults(self, ctx: Context) -> None:
        """Apply the defaults of the organisation's kind (a government body gets two-step sign-in,
        approval chains and the Hijri calendar beside the Gregorian one)."""
        not_wired("tenancy.tenant.kind_defaults")

    async def update_profile(self, ctx: Context, changes: Mapping[str, object]) -> Tenant:
        """Change the organisation's names in both languages and its default language."""
        not_wired("tenancy.tenant.profile")

    async def set_branding(self, ctx: Context, logo_ref: str, colours: Mapping[str, str]) -> None:
        """Set the logo and colours the web app, cards and emails show."""
        not_wired("tenancy.tenant.branding")

    async def set_data_region(self, ctx: Context, region: str) -> None:
        """Pin where the organisation's data is kept; refused once data exists elsewhere."""
        not_wired("tenancy.tenant.data_region")

    async def convert_trial(self, ctx: Context) -> Tenant:
        """End a trial and make the organisation a full one."""
        not_wired("tenancy.tenant.trial")

    async def suspend(self, ctx: Context, reason: str) -> Tenant:
        """Suspend the organisation: nobody signs in, nothing posts, the data stays."""
        not_wired("tenancy.tenant.suspend")

    async def resume(self, ctx: Context) -> Tenant:
        """Lift a suspension."""
        not_wired("tenancy.tenant.resume")

    async def schedule_deletion(self, ctx: Context) -> Tenant:
        """Schedule the organisation's deletion after its retention period, unless a legal hold stops it."""
        not_wired("tenancy.tenant.delete")

    async def cancel_deletion(self, ctx: Context) -> Tenant:
        """Take back a scheduled deletion while it is still pending."""
        not_wired("tenancy.tenant.cancel_deletion")

    async def purge_due(self, ctx: Context) -> None:
        """Delete an organisation whose deletion is due, and write its deletion receipt."""
        not_wired("tenancy.tenant.purge")

    async def export_all(self, ctx: Context) -> UUID:
        """Start an export of all the organisation's data; return the job id."""
        not_wired("tenancy.tenant.export")

    async def transfer_ownership(self, ctx: Context, to_member: MemberId) -> None:
        """Make another member the owner; the old owner keeps the admin role."""
        not_wired("tenancy.tenant.transfer_ownership")
