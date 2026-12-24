"""Per-organisation and per-workspace settings over the install's.

The effective value of a setting is the last layer that sets it: shipped defaults, the settings file,
the environment, the organisation (``tenant_settings``), then the workspace (``workspace_settings``).
Some keys are install-only (the database, the vault) and an organisation cannot override them.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from enum import StrEnum

from kazsocial.config.settings import Settings
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId

logger = logging.getLogger(__name__)

#: Reads the stored overrides of a tenant (or of one workspace when given).
OverrideLoader = Callable[[Context, WorkspaceId | None], Awaitable[Mapping[str, object]]]

#: Settings an organisation may never override.
INSTALL_ONLY_PREFIXES: tuple[str, ...] = (
    "database.", "secrets.", "deployment.", "jobs.", "security.tls.", "security.trusted_proxies.",
)


class SettingsLayer(StrEnum):
    DEFAULTS = "defaults"
    FILE = "file"
    ENVIRONMENT = "environment"
    TENANT = "tenant"
    WORKSPACE = "workspace"


class SettingsResolver:
    """The one answer to "what is this setting for this organisation and workspace?"."""

    def __init__(self, install: Settings, load: OverrideLoader) -> None:
        self._install = install
        self._load = load

    async def for_tenant(self, ctx: Context) -> Mapping[str, object]:
        """The organisation's own overrides."""
        not_wired("config.tenant_overrides")

    async def for_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Mapping[str, object]:
        """The workspace's own overrides."""
        not_wired("config.workspace_overrides")

    async def effective(self, ctx: Context) -> Settings:
        """The settings in force for ``ctx`` (its workspace when bound)."""
        not_wired("config.effective")

    async def explain(self, ctx: Context, key: str) -> list[tuple[SettingsLayer, object]]:
        """Each layer that sets *key*, in order, with its value (secrets as references)."""
        not_wired("config.effective")

    async def invalidate(self, ctx: Context, key: str | None = None) -> None:
        """Drop cached values after a change, so it applies without a restart."""
        not_wired("config.reload")
