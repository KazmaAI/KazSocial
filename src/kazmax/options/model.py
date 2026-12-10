"""What an option is."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from kazmax.core.i18n import Bilingual


class Area(StrEnum):
    """The areas of the framework. A new area is a decision (docs/04-decisions.md)."""

    CORE = "core"
    TENANCY = "tenancy"
    IDENTITY = "identity"
    AUTHZ = "authz"
    X_ACCOUNTS = "x_accounts"
    X_API = "x_api"
    X_WORKFLOWS = "x_workflows"
    AGENT = "agent"
    BEHAVIOUR = "behaviour"
    APPROVALS = "approvals"
    MEMORY = "memory"
    KNOWLEDGE = "knowledge"
    MODELS = "models"
    TOOLS = "tools"
    MODERATION = "moderation"
    CHANNELS = "channels"
    NOTIFICATIONS = "notifications"
    SCHEDULING = "scheduling"
    JOBS = "jobs"
    EFFECTS = "effects"
    SECURITY = "security"
    PRIVACY = "privacy"
    AUDIT = "audit"
    EVENTS = "events"
    API = "api"
    UI = "ui"
    I18N = "i18n"
    ACCESSIBILITY = "accessibility"
    ANALYTICS = "analytics"
    STORAGE = "storage"
    OBSERVABILITY = "observability"
    METERING = "metering"
    DEPLOYMENT = "deployment"
    PLUGINS = "plugins"
    TESTING = "testing"


class Status(StrEnum):
    WIRED = "wired"
    STUB = "stub"


@dataclass(frozen=True, slots=True)
class Option:
    """One option of the framework.

    ``anchor`` says where the option lives, in one of three forms:

    * ``py:<module>:<qualified name>``: a class, function or method;
    * ``table:<name>``: a table in ``kazmax/db/migrations``;
    * ``xop:<operationId>``: an operation in ``kazmax/adapters/x/operations.json``.
    """

    id: str
    area: Area
    title: Bilingual
    anchor: str
    status: Status = Status.STUB
    #: Other options this one needs, by id.
    requires: tuple[str, ...] = ()
    #: One line on what it is, where it comes from or what limits it.
    notes: str = ""
