"""The context every port and service method receives first.

There is no global "current tenant". Every call carries its tenant, actor,
language and trace explicitly, and a context cannot exist without a tenant:
work with no tenant reads nothing and writes nothing (docs/03-lessons.md,
lesson 1).
"""

from __future__ import annotations

import contextvars
from dataclasses import dataclass, field, replace
from enum import StrEnum
from uuid import UUID

from kazsocial.kernel.errors import NoTenant, NotPermitted, RefusedBeforeEffect
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import TenantId, WorkspaceId


class ActorKind(StrEnum):
    """Who is acting."""

    MEMBER = "member"
    SERVICE_ACCOUNT = "service_account"
    API_KEY = "api_key"
    SYSTEM = "system"  # scheduled or background work, always under a tenant


@dataclass(frozen=True, slots=True)
class Actor:
    kind: ActorKind
    id: UUID


@dataclass(frozen=True, slots=True)
class Context:
    """One request's tenant, workspace, actor, language, trace and permissions."""

    tenant_id: TenantId
    actor: Actor
    trace_id: str
    locale: Locale = Locale.EN
    workspace_id: WorkspaceId | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.tenant_id is None:
            raise NoTenant()

    def in_workspace(self, workspace_id: WorkspaceId) -> Context:
        """The same context, bound to *workspace_id*."""
        return replace(self, workspace_id=workspace_id)

    def require_workspace(self) -> WorkspaceId:
        """The bound workspace, or a refusal before anything is done."""
        if self.workspace_id is None:
            raise RefusedBeforeEffect("Choose a workspace first.", reason="no_workspace")
        return self.workspace_id

    def can(self, permission: str) -> bool:
        return permission in self.permissions

    def require(self, permission: str) -> None:
        """Refuse unless the actor holds *permission*."""
        if permission not in self.permissions:
            raise NotPermitted(permission)


#: What a log line says of the work being done now. Each task has its own copy.
_LOG_FIELDS: contextvars.ContextVar[dict[str, str]] = contextvars.ContextVar("kazsocial_log", default={})


def bind_log(ctx: Context) -> dict[str, str]:
    """Call where work starts: its organisation, workspace and trace go on every line."""
    fields = {"tenant_id": str(ctx.tenant_id), "trace_id": ctx.trace_id}
    if ctx.workspace_id is not None:
        fields["workspace_id"] = str(ctx.workspace_id)
    _LOG_FIELDS.set(fields)
    return fields


def log_fields() -> dict[str, str]:
    """What the current work bound, the trace as it came: a writer masks it."""
    return dict(_LOG_FIELDS.get())
