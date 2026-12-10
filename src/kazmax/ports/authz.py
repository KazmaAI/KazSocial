"""Authorisation: roles, grants at a scope, and the one decision of who may do what.

A member holds roles at a scope: the whole organisation, one unit of its
tree, one workspace, or one X account. A grant may carry conditions (a time
window, a network, a fresh second factor) and an end date. The permission
catalogue is :data:`kazmax.authz.permissions.PERMISSIONS`; the built-in roles
are :data:`kazmax.authz.roles.BUILTIN_ROLES`.

There is one answer per decision (docs/03-lessons.md, lesson 9): every
surface asks :class:`PolicyEnginePort` through
:class:`kazmax.services.identity.access.AuthzService`, never a copy of the rule.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.ids import MemberId
from kazmax.kernel.base import Port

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
    X_ACCOUNT = "x_account"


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
        description: Bilingual | None = None,
    ) -> Role:
        """Change a custom role. Built-in roles are fixed."""

    @abstractmethod
    async def delete_role(self, ctx: Context, role_id: RoleId) -> None:
        """Delete a custom role nobody holds."""

    @abstractmethod
    async def grant(self, ctx: Context, grant: RoleGrant) -> RoleGrant:
        """Give a role at a scope."""

    @abstractmethod
    async def revoke(self, ctx: Context, grant_id: GrantId) -> None:
        """Take a grant back."""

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
