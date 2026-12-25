"""The life of an organisation: provisioning, profile, suspension, deletion and export."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.tenancy.ports import RoleStore
from kazsocial.modules.tenancy.ports import (
    FeatureFlagPort,
    MemberStore,
    OrgStore,
    SettingsStore,
    Tenant,
    TenantRequest,
    TenantStatus,
    TenantStore,
)


#: How long a scheduled deletion waits. The database refuses less.
DELETION_WAIT = timedelta(days=30)


def _zone(name: str | None) -> None:
    if name is None:
        return
    try:
        ZoneInfo(name)
    except Exception:
        raise ConfigError("No such time zone. لا توجد منطقة زمنية بهذا الاسم.") from None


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
        secrets=None,
        objects=None,
    ) -> None:
        """*secrets* (the vault) and *objects* (the object store) are what a purge empties."""
        self.tenants = tenants
        self.orgs = orgs
        self.members = members
        self.roles = roles
        self.settings = settings
        self.flags = flags
        self.secrets = secrets
        self.objects = objects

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
        """Change ``name``, ``name_ar``, ``default_locale`` or ``time_zone``."""
        allowed = {"name", "name_ar", "default_locale", "time_zone"}
        if not changes or set(changes) - allowed:
            raise ConfigError(
                "Only names, language and time zone. الأسماء واللغة والمنطقة الزمنية فقط.")
        cleaned = {key: str(value).strip() for key, value in changes.items()}
        if not all(cleaned.values()) or cleaned.get("default_locale", "en") not in ("en", "ar"):
            raise ConfigError("That value is not one. هذه القيمة غير صالحة.")
        _zone(cleaned.get("time_zone"))
        return await self.tenants.update_tenant(ctx, cleaned)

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
        """Stop an organisation. The database's owner only."""
        if not reason.strip():
            raise ConfigError("Give a reason. اذكر السبب.")
        return await self.tenants.set_status(ctx, TenantStatus.SUSPENDED, reason.strip())

    async def resume(self, ctx: Context) -> Tenant:
        """Start a suspended organisation again. The database's owner only."""
        return await self.tenants.set_status(ctx, TenantStatus.ACTIVE, "resumed")

    async def schedule_deletion(self, ctx: Context) -> Tenant:
        """Delete after the waiting time; until then it works as before and may be cancelled."""
        # The minutes keep a slow clock from falling short of the database's floor.
        due = datetime.now(timezone.utc) + DELETION_WAIT + timedelta(minutes=5)
        return await self.tenants.schedule_deletion(ctx, due)

    async def cancel_deletion(self, ctx: Context) -> Tenant:
        """Take back a scheduled deletion."""
        return await self.tenants.cancel_deletion(ctx)

    async def purge_due(self, ctx: Context) -> None:
        """Remove a due organisation for good. A job of the database's owner.

        Refused while not due or under a legal hold, before anything is removed.
        A run that stops part way is run again.
        """
        if ctx.actor.kind is not ActorKind.SYSTEM:
            raise NotPermitted("operator.tenants.manage")
        if self.secrets is None:
            raise ConfigError("No vault is configured. الخزنة غير مهيأة.")
        await self.tenants.begin_purge(ctx, has_object_store=self.objects is not None)
        for found in await self.secrets.list_secrets(ctx):
            await self.secrets.delete(ctx, found.ref)
        if self.objects is not None:
            # The store keeps each organisation apart, so "" is all of this one's.
            await self.objects.delete_prefix(ctx, "")
        await self.tenants.purge(ctx)

    async def export_all(self, ctx: Context) -> UUID:
        """Start an export of all the organisation's data; return the job id."""
        not_wired("tenancy.tenant.export")

    async def transfer_ownership(self, ctx: Context, to_member: MemberId) -> None:
        """An owner gives ownership to another active member and stops being owner."""
        await self.tenants.transfer_ownership(ctx, to_member)
