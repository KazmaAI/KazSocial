"""The areas of today's code, and the option types (which live in the kernel)."""

from __future__ import annotations

from enum import StrEnum

from kazmax.kernel.options import Option, Status

__all__ = ["Area", "Option", "Status"]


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
