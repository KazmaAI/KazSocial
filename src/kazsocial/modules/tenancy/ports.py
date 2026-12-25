"""Tenancy: organisations, their unit tree, workspaces, members, invitations and settings.

The organisation (the tenant) is the boundary of everything KazSocial keeps:
every row carries it and every call names it through
:class:`~kazsocial.kernel.context.Context`. Roles and grants are in
:mod:`kazsocial.modules.tenancy.ports`; sign-in is in :mod:`kazsocial.modules.identity.ports`.

The listing types (:class:`~kazsocial.kernel.paging.PageRequest`,
:class:`~kazsocial.kernel.paging.PageOf`) and the numeral and calendar systems
(:class:`~kazsocial.kernel.i18n.NumeralSystem`, :class:`~kazsocial.kernel.i18n.CalendarSystem`)
live in the core; this module uses them and still re-exports them for older imports.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import ClassVar, NewType, Protocol
from uuid import UUID

from kazsocial.modules.tenancy.services.permissions import PERMISSIONS as PERMISSIONS
from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import CalendarSystem, Locale, NumeralSystem
from kazsocial.kernel.ids import MemberId, OrgUnitId, TenantId, UserId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Port, tenantless
from kazsocial.kernel.i18n import Bilingual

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


class WorkspaceStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    SUSPENDED = "suspended"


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
    """``org_units``: one node of the organisation's tree: a ministry, a department, a team."""

    __columns__: ClassVar[dict[str, str]] = {"name": "name_en"}

    id: OrgUnitId
    name: str
    kind: OrgUnitKind
    parent_id: OrgUnitId | None = None
    name_ar: str = ""
    code: str = ""


@dataclass(frozen=True, slots=True)
class Workspace:
    """``workspaces``: a working area with its own X accounts, members' roles and settings."""

    __columns__: ClassVar[dict[str, str]] = {"name": "name_en"}

    id: WorkspaceId
    name: str
    name_ar: str = ""
    org_unit_id: OrgUnitId | None = None
    status: WorkspaceStatus = WorkspaceStatus.ACTIVE


@dataclass(frozen=True, slots=True)
class WorkspaceContent:
    """Rows of one table that name a workspace."""

    table: str
    count: int
    #: They must be removed by their own module before the workspace is deleted.
    blocks: bool


@dataclass(frozen=True, slots=True)
class Member:
    """``members``: a user's membership of one organisation."""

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
    #: The language of an account made for an invited address.
    locale: Locale = Locale.EN


@dataclass(frozen=True, slots=True)
class Invitation:
    """``invitations``: an invitation by email or by link. Only a digest of its token is kept."""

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
    """``tenant_domains``: an email domain the organisation has proven it owns."""

    __columns__: ClassVar[dict[str, str]] = {"check": "verification_method"}

    id: DomainId
    domain: str
    status: DomainStatus
    check: DomainCheck
    join_policy: JoinPolicy = JoinPolicy.OFF
    default_role_key: str = "viewer"
    verified_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class MemberPreferences:
    """How one member reads KazSocial: language, look, digits, calendar and time."""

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
    """``feature_flags``: a switch for a feature, for the whole organisation or one workspace."""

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
        """Create an organisation with its first member, the owner, in one step.

        The database owner's act: the runtime's own role is refused.
        """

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

    async def begin_purge(self, ctx: Context, *, has_object_store: bool) -> None:
        """Refuse a purge that is not due or is held; after it nothing is cancelled."""
        self._not_wired()

    async def transfer_ownership(self, ctx: Context, to_member: MemberId) -> None:
        """The acting owner gives ownership to another active member."""
        self._not_wired()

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
        viewer: MemberId | None = None,
    ) -> PageOf[Workspace]:
        """The organisation's workspaces. With a *viewer*, those that member may see."""

    @abstractmethod
    async def workspace_version(self, ctx: Context, workspace_id: WorkspaceId) -> datetime:
        """When the workspace last changed, to name in a change."""

    @abstractmethod
    async def update_workspace(
        self, ctx: Context, workspace_id: WorkspaceId,
        changes: Mapping[str, object], version: datetime | None = None
    ) -> Workspace:
        """Rename a workspace or move it to another unit."""

    @abstractmethod
    async def set_archived(self, ctx: Context, workspace_id: WorkspaceId, archived: bool) -> Workspace:
        """Archive a workspace (read-only, nothing posts) or bring it back."""

    @abstractmethod
    async def delete_workspace(self, ctx: Context, workspace_id: WorkspaceId, name: str) -> None:
        """Delete an archived workspace. *name* is its own name, typed again."""

    async def workspace_contents(
        self, ctx: Context, workspace_id: WorkspaceId
    ) -> tuple[WorkspaceContent, ...]:
        """What goes with a workspace, and what stops its deletion."""
        self._not_wired()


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


class InvitationMail(Protocol):
    """Sends an invitation's token to its address. The installation supplies it:
    no mail sender is built yet."""

    async def invitation(self, email: str, token: str, locale: Locale, message: str) -> None: ...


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
    async def set_settings(self, ctx: Context, values: Mapping[str, object]) -> None:
        """Set several of the organisation's settings in one transaction: all or none."""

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
    """Feature switches, kept by KazSocial (``feature_flags``) or by an outside flag service."""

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


# ============================================================================
# authz (merged from the legacy kazsocial/ports/authz.py)
#
# Authorisation: roles, grants at a scope, and the one decision of who may do what.
# 
# A member holds roles at a scope: the whole organisation, one unit of its
# tree, one workspace, or one X account. A grant may carry conditions (a time
# window, a network, a fresh second factor) and an end date. The permission
# catalogue is :data:`kazsocial.modules.tenancy.services.permissions.PERMISSIONS`; the built-in roles
# are :data:`kazsocial.modules.tenancy.services.roles.BUILTIN_ROLES`.
# 
# There is one answer per decision (docs/03-lessons.md, lesson 9): every
# surface asks :class:`PolicyEnginePort` through
# :class:`kazsocial.modules.identity.services.access.AuthzService`, never a copy of the rule.
# ============================================================================

RoleId = NewType("RoleId", UUID)
GrantId = NewType("GrantId", UUID)
FourEyesRuleId = NewType("FourEyesRuleId", UUID)
SeparationRuleId = NewType("SeparationRuleId", UUID)
AccessReviewId = NewType("AccessReviewId", UUID)
ElevationId = NewType("ElevationId", UUID)


class ScopeKind(StrEnum):
    """Where a role applies."""

    TENANT = "tenant"
    ORG_UNIT = "org_unit"  # the unit and everything under it
    WORKSPACE = "workspace"
    ACCOUNT = "account"


class PrincipalKind(StrEnum):
    MEMBER = "member"
    SERVICE_ACCOUNT = "service_account"
    API_KEY = "api_key"
    DIRECTORY_GROUP = "directory_group"


class ConditionKind(StrEnum):
    """A condition a grant holds only under."""

    TIME_WINDOW = "time_window"  # days and hours in a time zone
    IP_RANGE = "ip_range"  # CIDR blocks
    SECOND_FACTOR_WITHIN = "second_factor_within"  # minutes since the last second factor
    TRUSTED_DEVICE = "trusted_device"
    RISK_AT_MOST = "risk_at_most"  # only actions at or below a risk level
    VALID_FROM = "valid_from"
    VALID_UNTIL = "valid_until"


class Effect(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


class ReviewStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class ElevationStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    DENIED = "denied"
    EXPIRED = "expired"


@dataclass(frozen=True, slots=True)
class Scope:
    kind: ScopeKind
    id: UUID | None = None  # None only for the whole organisation


@dataclass(frozen=True, slots=True)
class Principal:
    kind: PrincipalKind
    id: UUID


@dataclass(frozen=True, slots=True)
class Condition:
    kind: ConditionKind
    params: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Role:
    """A named set of permissions: built in (fixed) or made by the organisation."""

    id: RoleId
    key: str
    title: Bilingual
    permissions: frozenset[str]
    builtin: bool = False
    description: Bilingual | None = None


@dataclass(frozen=True, slots=True)
class RoleGrant:
    """A role held by a principal at a scope, under conditions."""

    id: GrantId
    principal: Principal
    role_id: RoleId
    scope: Scope
    conditions: tuple[Condition, ...] = ()
    expires_at: datetime | None = None
    granted_by: MemberId | None = None


@dataclass(frozen=True, slots=True)
class AccessRequest:
    """May *principal* do *permission* on this scope (and resource)?"""

    principal: Principal
    permission: str
    scope: Scope
    resource_id: UUID | None = None
    #: Facts the conditions read: ``ip``, ``at``, ``second_factor_at``, ``device_trusted``, ``risk``.
    attributes: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AccessDecision:
    effect: Effect
    reason: str  # safe to show
    grant_id: GrantId | None = None
    needs_second_factor: bool = False
    needs_four_eyes: bool = False


@dataclass(frozen=True, slots=True)
class FourEyesRule:
    """An action that needs more than one person: the actor never approves their own."""

    id: FourEyesRuleId
    permission: str
    scope: Scope
    approvers_needed: int = 2
    approver_role_keys: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class SeparationRule:
    """Permissions no single principal may hold together (separation of duties)."""

    id: SeparationRuleId
    name: str
    permissions: frozenset[str]


@dataclass(frozen=True, slots=True)
class AccessReview:
    """A periodic check that every grant is still needed."""

    id: AccessReviewId
    scope: Scope
    started_by: MemberId
    due_at: datetime
    status: ReviewStatus = ReviewStatus.OPEN


@dataclass(frozen=True, slots=True)
class ElevationRequest:
    """Just-in-time access: a role for a few minutes, approved by someone else."""

    id: ElevationId
    principal: Principal
    role_id: RoleId
    scope: Scope
    minutes: int
    reason: str
    status: ElevationStatus = ElevationStatus.PENDING


class RoleStore(Port):
    """Roles and grants (``roles``, ``role_permissions``, ``member_roles``).

    A grant row holds its principal (member, service account, API key or
    directory group), its scope (``scope_kind``, ``scope_id``) and its conditions.
    """

    @abstractmethod
    async def list_roles(self, ctx: Context) -> tuple[Role, ...]:
        """Built-in and custom roles."""

    @abstractmethod
    async def get_role(self, ctx: Context, role_id: RoleId) -> Role:
        """One role."""

    @abstractmethod
    async def role_by_key(self, ctx: Context, key: str) -> Role | None:
        """The role with this key."""

    @abstractmethod
    async def create_role(
        self,
        ctx: Context,
        key: str,
        title: Bilingual,
        permissions: frozenset[str],
        *,
        description: Bilingual | None = None,
    ) -> Role:
        """A custom role; every permission must be in the catalogue."""

    @abstractmethod
    async def update_role(
        self,
        ctx: Context,
        role_id: RoleId,
        *,
        title: Bilingual | None = None,
        permissions: frozenset[str] | None = None,
        description: Bilingual | None = None, version: datetime | None = None,
    ) -> Role:
        """Change a custom role. Built-in roles are fixed."""

    @abstractmethod
    async def role_version(self, ctx: Context, role_id: RoleId) -> datetime:
        """When the role last changed, to name in a change."""

    @abstractmethod
    async def delete_role(self, ctx: Context, role_id: RoleId, version: datetime | None = None) -> None:
        """Delete a custom role nobody holds."""

    @abstractmethod
    async def grant(self, ctx: Context, grant: RoleGrant) -> RoleGrant:
        """Give a role at a scope."""

    @abstractmethod
    async def revoke(self, ctx: Context, grant_id: GrantId) -> None:
        """Take a grant back."""

    async def may(
        self, ctx: Context, principal: Principal, permission: str, scope: Scope
    ) -> bool:
        """Whether the principal holds the permission at the scope, now."""
        self._not_wired()

    async def permissions_of(
        self, ctx: Context, principal: Principal, permissions: tuple[str, ...] | None,
        scope: Scope,
    ) -> frozenset[str]:
        """Which of *permissions* the principal holds at the scope, now. None asks
        about the whole catalogue."""
        self._not_wired()

    @abstractmethod
    async def grants_of(self, ctx: Context, principal: Principal) -> tuple[RoleGrant, ...]:
        """Every grant a principal holds."""

    @abstractmethod
    async def grants_on(self, ctx: Context, scope: Scope) -> tuple[RoleGrant, ...]:
        """Every grant at a scope."""


class PolicyEnginePort(Port):
    """The one place that decides whether an action is allowed."""

    @abstractmethod
    async def decide(self, ctx: Context, request: AccessRequest) -> AccessDecision:
        """Allow or deny, with the reason and any step-up or four-eyes requirement."""

    @abstractmethod
    async def decide_many(
        self, ctx: Context, requests: tuple[AccessRequest, ...]
    ) -> tuple[AccessDecision, ...]:
        """Several decisions at once, in order (to draw a page's buttons)."""

    @abstractmethod
    async def permissions_of(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        """Every permission a principal holds at a scope, conditions as of now."""

    @abstractmethod
    async def explain(self, ctx: Context, request: AccessRequest) -> tuple[str, ...]:
        """Why a decision comes out as it does, step by step, for an administrator."""

    @abstractmethod
    async def reload(self, ctx: Context) -> None:
        """Load the organisation's roles, grants and rules again (or push them to the outside engine)."""


class AccessGovernancePort(Port):
    """Four-eyes rules, separation of duties, access reviews and just-in-time elevation."""

    @abstractmethod
    async def list_four_eyes_rules(self, ctx: Context) -> tuple[FourEyesRule, ...]:
        """Every four-eyes rule."""

    @abstractmethod
    async def save_four_eyes_rule(self, ctx: Context, rule: FourEyesRule) -> FourEyesRule:
        """Create or change a four-eyes rule."""

    @abstractmethod
    async def delete_four_eyes_rule(self, ctx: Context, rule_id: FourEyesRuleId) -> None:
        """Delete a four-eyes rule."""

    @abstractmethod
    async def list_separation_rules(self, ctx: Context) -> tuple[SeparationRule, ...]:
        """Every separation-of-duties rule."""

    @abstractmethod
    async def save_separation_rule(self, ctx: Context, rule: SeparationRule) -> SeparationRule:
        """Create or change a separation-of-duties rule."""

    @abstractmethod
    async def delete_separation_rule(self, ctx: Context, rule_id: SeparationRuleId) -> None:
        """Delete a separation-of-duties rule."""

    @abstractmethod
    async def separation_conflicts(self, ctx: Context, principal: Principal) -> tuple[str, ...]:
        """The rules a principal's grants break; empty when none."""

    @abstractmethod
    async def start_review(self, ctx: Context, scope: Scope, due_at: datetime) -> AccessReview:
        """Open an access review of every grant at a scope."""

    @abstractmethod
    async def review_items(self, ctx: Context, review_id: AccessReviewId) -> tuple[RoleGrant, ...]:
        """The grants a review covers."""

    @abstractmethod
    async def decide_review_item(
        self, ctx: Context, review_id: AccessReviewId, grant_id: GrantId, keep: bool, note: str
    ) -> None:
        """Keep or revoke one grant under review."""

    @abstractmethod
    async def close_review(self, ctx: Context, review_id: AccessReviewId) -> AccessReview:
        """Close a review; grants nobody kept are revoked."""

    @abstractmethod
    async def request_elevation(self, ctx: Context, request: ElevationRequest) -> ElevationRequest:
        """Ask for a role for a few minutes."""

    @abstractmethod
    async def decide_elevation(
        self, ctx: Context, elevation_id: ElevationId, approve: bool
    ) -> ElevationRequest:
        """Approve or deny an elevation; never by the person who asked."""

    @abstractmethod
    async def active_elevations(self, ctx: Context) -> tuple[ElevationRequest, ...]:
        """Elevations in force now."""
