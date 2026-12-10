"""Tenancy: organisations, their unit tree, workspaces, members, invitations and settings.

The organisation (the tenant) is the boundary of everything KazmaX keeps:
every row carries it and every call names it through
:class:`~kazmax.kernel.context.Context`. Roles and grants are in
:mod:`kazmax.ports.authz`; sign-in is in :mod:`kazmax.ports.identity`.

The listing types (:class:`~kazmax.kernel.paging.PageRequest`,
:class:`~kazmax.kernel.paging.PageOf`) and the numeral and calendar systems
(:class:`~kazmax.kernel.i18n.NumeralSystem`, :class:`~kazmax.kernel.i18n.CalendarSystem`)
live in the core; this module uses them and still re-exports them for older imports.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import CalendarSystem, Locale, NumeralSystem
from kazmax.kernel.ids import MemberId, OrgUnitId, TenantId, UserId, WorkspaceId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.kernel.base import Port, tenantless

InvitationId = NewType("InvitationId", UUID)
JoinRequestId = NewType("JoinRequestId", UUID)
DomainId = NewType("DomainId", UUID)


# --- enums ---------------------------------------------------------------------------------------


class HostingMode(StrEnum):
    """How organisations share an install."""

    SINGLE_TENANT = "single_tenant"  # one organisation, self-hosted
    MULTI_TENANT = "multi_tenant"  # many organisations in one database, row-level security
    SILO = "silo"  # many organisations, each in its own database


class TenantKind(StrEnum):
    """What kind of organisation a tenant is; it chooses sensible defaults."""

    COMPANY = "company"
    GOVERNMENT = "government"
    NON_PROFIT = "non_profit"
    EDUCATION = "education"
    INDIVIDUAL = "individual"


class TenantStatus(StrEnum):
    """Where a tenant is in its life."""

    TRIAL = "trial"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETION_SCHEDULED = "deletion_scheduled"
    DELETED = "deleted"


class OrgUnitKind(StrEnum):
    """A level of the organisation's tree (a ministry, a department, a team)."""

    MINISTRY = "ministry"
    AUTHORITY = "authority"
    AGENCY = "agency"
    SECTOR = "sector"
    DEPARTMENT = "department"
    DIVISION = "division"
    SECTION = "section"
    OFFICE = "office"
    BRANCH = "branch"
    TEAM = "team"
    OTHER = "other"


class MemberStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REMOVED = "removed"


class MemberKind(StrEnum):
    """Who a member is to the organisation."""

    STAFF = "staff"
    CONTRACTOR = "contractor"
    AGENCY_PARTNER = "agency_partner"  # an outside agency working on the accounts
    GUEST = "guest"  # an outside reviewer, such as legal counsel


class InvitationKind(StrEnum):
    EMAIL = "email"
    LINK = "link"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    REVOKED = "revoked"


class JoinRequestStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class JoinPolicy(StrEnum):
    """What happens when someone with a verified domain's address signs in."""

    OFF = "off"
    REQUEST = "request"  # they may ask to join; an admin decides
    AUTOMATIC = "automatic"  # they join with the domain's default role


class DomainCheck(StrEnum):
    """How a domain is proven to belong to the organisation."""

    DNS_TXT = "dns_txt"
    HTTP_FILE = "http_file"
    ADMIN_EMAIL = "admin_email"


class DomainStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    FAILED = "failed"
    EXPIRED = "expired"


class SettingScope(StrEnum):
    TENANT = "tenant"
    WORKSPACE = "workspace"


class Theme(StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"
    HIGH_CONTRAST = "high_contrast"


class HourCycle(StrEnum):
    H12 = "h12"
    H23 = "h23"


# --- values --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Tenant:
    """An organisation: a company, a government body or one person."""

    id: TenantId
    name: str
    slug: str
    kind: TenantKind
    status: TenantStatus
    name_ar: str = ""
    default_locale: Locale = Locale.EN
    #: Where its data must stay (a region code of the deployment), empty for anywhere.
    data_region: str = ""
    deletion_due_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class TenantRequest:
    """What provisioning a new organisation asks for."""

    name: str
    kind: TenantKind
    owner_email: str
    name_ar: str = ""
    slug: str | None = None
    default_locale: Locale = Locale.EN
    data_region: str = ""
    trial: bool = False


@dataclass(frozen=True, slots=True)
class OrgUnit:
    """One node of the organisation's tree: a ministry, a department, a team."""

    id: OrgUnitId
    name: str
    kind: OrgUnitKind
    parent_id: OrgUnitId | None = None
    name_ar: str = ""
    code: str = ""


@dataclass(frozen=True, slots=True)
class Workspace:
    """A working area with its own X accounts, members' roles and settings."""

    id: WorkspaceId
    name: str
    name_ar: str = ""
    org_unit_id: OrgUnitId | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class Member:
    """A user's membership of one organisation."""

    id: MemberId
    user_id: UserId
    email: str
    display_name: str
    status: MemberStatus
    kind: MemberKind = MemberKind.STAFF
    org_unit_id: OrgUnitId | None = None
    joined_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class InvitationRequest:
    """What an invitation offers."""

    kind: InvitationKind
    role_keys: tuple[str, ...]
    email: str | None = None
    workspace_id: WorkspaceId | None = None
    valid_for: timedelta = timedelta(days=3)
    max_uses: int = 1
    member_kind: MemberKind = MemberKind.STAFF
    message: str = ""


@dataclass(frozen=True, slots=True)
class Invitation:
    """An invitation by email or by link. Only a digest of its token is kept."""

    id: InvitationId
    kind: InvitationKind
    role_keys: tuple[str, ...]
    invited_by: MemberId
    expires_at: datetime
    status: InvitationStatus
    email: str | None = None
    workspace_id: WorkspaceId | None = None
    uses_left: int = 1


@dataclass(frozen=True, slots=True)
class JoinRequest:
    """Someone with a verified domain's address asking to join."""

    id: JoinRequestId
    user_id: UserId
    email: str
    domain: str
    status: JoinRequestStatus
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TenantDomain:
    """An email domain the organisation has proven it owns."""

    id: DomainId
    domain: str
    status: DomainStatus
    check: DomainCheck
    join_policy: JoinPolicy = JoinPolicy.OFF
    default_role_key: str = "viewer"
    verified_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class MemberPreferences:
    """How one member reads KazmaX: language, look, digits, calendar and time."""

    locale: Locale = Locale.EN
    theme: Theme = Theme.SYSTEM
    numerals: NumeralSystem = NumeralSystem.LATIN
    calendar: CalendarSystem = CalendarSystem.GREGORIAN
    #: Both calendars side by side (Gregorian with the Hijri date beside it).
    second_calendar: CalendarSystem | None = None
    time_zone: str = "UTC"
    hour_cycle: HourCycle = HourCycle.H23
    #: ISO weekday the week starts on: 1 Monday ... 6 Saturday, 7 Sunday.
    first_day_of_week: int = 7
    reduced_motion: bool = False
    text_scale: float = 1.0
    screen_reader_hints: bool = False


@dataclass(frozen=True, slots=True)
class FeatureFlag:
    """A switch for a feature, for the whole organisation or one workspace."""

    key: str
    enabled: bool
    workspace_id: WorkspaceId | None = None
    rollout_percent: int = 100
    variant: str = ""
    rules: Mapping[str, str] = field(default_factory=dict)


# --- ports ---------------------------------------------------------------------------------------


class TenantStore(Port):
    """Organisations, their lifecycle and their verified domains (``tenants``, ``tenant_domains``)."""

    @tenantless
    @abstractmethod
    async def create_tenant(self, request: TenantRequest) -> Tenant:
        """Create an organisation; it starts with no member until its owner accepts."""

    @tenantless
    @abstractmethod
    async def list_tenants(self, page: PageRequest, status: TenantStatus | None = None) -> PageOf[Tenant]:
        """Every organisation of the install, for the operator of a multi-tenant install."""

    @tenantless
    @abstractmethod
    async def resolve_host(self, host: str) -> TenantId | None:
        """The organisation a host name (a subdomain or custom domain) belongs to."""

    @tenantless
    @abstractmethod
    async def resolve_slug(self, slug: str) -> TenantId | None:
        """The organisation with this short name."""

    @tenantless
    @abstractmethod
    async def resolve_email_domain(self, domain: str) -> TenantId | None:
        """The organisation that verified this email domain."""

    @abstractmethod
    async def get_tenant(self, ctx: Context) -> Tenant:
        """The organisation of *ctx*."""

    @abstractmethod
    async def update_tenant(self, ctx: Context, changes: Mapping[str, object]) -> Tenant:
        """Change the organisation's names, default language or region."""

    @abstractmethod
    async def set_status(self, ctx: Context, status: TenantStatus, reason: str) -> Tenant:
        """Suspend, resume or end the organisation's trial."""

    @abstractmethod
    async def schedule_deletion(self, ctx: Context, due_at: datetime) -> Tenant:
        """Mark the organisation for deletion at *due_at*, after its retention period."""

    @abstractmethod
    async def cancel_deletion(self, ctx: Context) -> Tenant:
        """Take back a scheduled deletion."""

    @abstractmethod
    async def purge(self, ctx: Context) -> None:
        """Delete every row of the organisation once its deletion is due and no hold stops it."""

    @abstractmethod
    async def add_domain(self, ctx: Context, domain: str, check: DomainCheck) -> TenantDomain:
        """Add an email domain to verify."""

    @abstractmethod
    async def list_domains(self, ctx: Context) -> tuple[TenantDomain, ...]:
        """The organisation's domains."""

    @abstractmethod
    async def update_domain(
        self,
        ctx: Context,
        domain_id: DomainId,
        *,
        status: DomainStatus | None = None,
        join_policy: JoinPolicy | None = None,
        default_role_key: str | None = None,
    ) -> TenantDomain:
        """Record a verification result, or change who may join through the domain."""

    @abstractmethod
    async def remove_domain(self, ctx: Context, domain_id: DomainId) -> None:
        """Remove a domain; nobody joins through it any more."""


class OrgStore(Port):
    """The organisation's unit tree and its workspaces (``org_units``, ``workspaces``)."""

    @abstractmethod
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
        """Add a unit under *parent_id* (the top of the tree when none)."""

    @abstractmethod
    async def update_org_unit(
        self, ctx: Context, unit_id: OrgUnitId, changes: Mapping[str, object]
    ) -> OrgUnit:
        """Rename a unit or change its kind or code."""

    @abstractmethod
    async def move_org_unit(self, ctx: Context, unit_id: OrgUnitId, parent_id: OrgUnitId | None) -> OrgUnit:
        """Move a unit, and everything under it, to another parent. Refuses a cycle."""

    @abstractmethod
    async def delete_org_unit(self, ctx: Context, unit_id: OrgUnitId) -> None:
        """Delete an empty unit."""

    @abstractmethod
    async def org_tree(self, ctx: Context) -> tuple[OrgUnit, ...]:
        """Every unit, parents before children."""

    @abstractmethod
    async def create_workspace(
        self, ctx: Context, name: str, *, org_unit_id: OrgUnitId | None = None, name_ar: str = ""
    ) -> Workspace:
        """Create a workspace, optionally under a unit."""

    @abstractmethod
    async def get_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        """One workspace."""

    @abstractmethod
    async def list_workspaces(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        org_unit_id: OrgUnitId | None = None,
        archived: bool = False,
    ) -> PageOf[Workspace]:
        """The organisation's workspaces."""

    @abstractmethod
    async def update_workspace(
        self, ctx: Context, workspace_id: WorkspaceId, changes: Mapping[str, object]
    ) -> Workspace:
        """Rename a workspace or move it to another unit."""

    @abstractmethod
    async def set_archived(self, ctx: Context, workspace_id: WorkspaceId, archived: bool) -> Workspace:
        """Archive a workspace (read-only, nothing posts) or bring it back."""

    @abstractmethod
    async def delete_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> None:
        """Delete an archived workspace, under the retention rules."""


class MemberStore(Port):
    """Members, invitations and join requests (``members``, ``invitations``)."""

    @abstractmethod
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
        """Make a user a member of the organisation."""

    @abstractmethod
    async def get_member(self, ctx: Context, member_id: MemberId) -> Member:
        """One member."""

    @abstractmethod
    async def member_for_user(self, ctx: Context, user_id: UserId) -> Member | None:
        """The membership of *user_id* in this organisation, if any."""

    @abstractmethod
    async def list_members(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        workspace_id: WorkspaceId | None = None,
        query: str | None = None,
        status: MemberStatus | None = None,
    ) -> PageOf[Member]:
        """Members, optionally of one workspace or matching *query* (folded text)."""

    @abstractmethod
    async def update_member(self, ctx: Context, member_id: MemberId, changes: Mapping[str, object]) -> Member:
        """Change a member's name, kind or unit."""

    @abstractmethod
    async def set_member_status(
        self, ctx: Context, member_id: MemberId, status: MemberStatus, reason: str
    ) -> Member:
        """Suspend, reactivate or remove a member."""

    @abstractmethod
    async def create_invitation(
        self, ctx: Context, request: InvitationRequest, invited_by: MemberId
    ) -> tuple[Invitation, str]:
        """Create an invitation; return it and its token, which is shown once and kept only as a digest."""

    @abstractmethod
    async def list_invitations(
        self, ctx: Context, page: PageRequest, *, status: InvitationStatus | None = None
    ) -> PageOf[Invitation]:
        """The organisation's invitations."""

    @abstractmethod
    async def set_invitation_status(
        self, ctx: Context, invitation_id: InvitationId, status: InvitationStatus
    ) -> Invitation:
        """Revoke or expire an invitation."""

    @tenantless
    @abstractmethod
    async def find_invitation(self, token: str) -> tuple[TenantId, Invitation] | None:
        """The organisation and invitation a presented token belongs to, before any tenant is known."""

    @abstractmethod
    async def redeem_invitation(self, ctx: Context, invitation_id: InvitationId, user_id: UserId) -> Member:
        """Spend one use of an invitation and make *user_id* a member, in one step."""

    @abstractmethod
    async def create_join_request(
        self, ctx: Context, user_id: UserId, email: str, domain: str
    ) -> JoinRequest:
        """Record a request to join through a verified domain."""

    @abstractmethod
    async def list_join_requests(self, ctx: Context, page: PageRequest) -> PageOf[JoinRequest]:
        """Pending and past join requests."""

    @abstractmethod
    async def decide_join_request(
        self, ctx: Context, request_id: JoinRequestId, accept: bool, decided_by: MemberId
    ) -> JoinRequest:
        """Accept or decline a join request."""


class SettingsStore(Port):
    """Organisation and workspace settings, and each member's preferences.

    Tables ``tenant_settings``, ``workspace_settings`` and ``member_preferences``.
    A setting holds a reference to a secret, never the secret itself.
    """

    @abstractmethod
    async def get_settings(
        self, ctx: Context, scope: SettingScope, scope_id: UUID | None = None
    ) -> Mapping[str, object]:
        """Every setting of the organisation, or of one workspace."""

    @abstractmethod
    async def set_setting(
        self, ctx: Context, scope: SettingScope, key: str, value: object, scope_id: UUID | None = None
    ) -> None:
        """Set one setting (validated by the configuration area before it gets here)."""

    @abstractmethod
    async def reset_setting(
        self, ctx: Context, scope: SettingScope, key: str, scope_id: UUID | None = None
    ) -> None:
        """Return one setting to its default."""

    @abstractmethod
    async def get_preferences(self, ctx: Context, member_id: MemberId) -> MemberPreferences:
        """A member's preferences."""

    @abstractmethod
    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: MemberPreferences
    ) -> None:
        """Save a member's preferences."""


class FeatureFlagPort(Port):
    """Feature switches, kept by KazmaX (``feature_flags``) or by an outside flag service."""

    @abstractmethod
    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        """Whether *key* is on for the organisation, its bound workspace and *member_id*."""

    @abstractmethod
    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        """The variant of a multi-valued flag, or an empty string."""

    @abstractmethod
    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        """Every flag set for the organisation."""

    @abstractmethod
    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        """Set a flag."""

    @abstractmethod
    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        """Remove a flag so its default applies again."""


class DomainVerifierPort(Port):
    """One way of proving that an email domain belongs to the organisation."""

    @abstractmethod
    async def challenge(self, ctx: Context, domain: TenantDomain) -> str:
        """The text to publish (a DNS record, a file, or the address a code was sent to)."""

    @abstractmethod
    async def check(self, ctx: Context, domain: TenantDomain) -> DomainStatus:
        """Look for the published proof now."""
