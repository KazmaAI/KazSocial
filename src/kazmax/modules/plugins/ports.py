"""Plugins: packages that add adapters and options, and where each tenant turns them on.

The installation record is ``plugin_installations``. Discovery and wiring stay in
``kazmax.plugins``, which imports this contract.

A plugin is a Python package. It publishes its adapters in the
``kazmax.adapters`` entry-point group (name: the option id, value:
``module:Class``) and its option declarations in ``kazmax.options`` (value:
a module exporting ``OPTIONS``). Its manifest says which KazmaX versions it
works with; an incompatible plugin stays disabled.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from kazmax.kernel.context import Context
from kazmax.kernel.base import Port

#: The entry-point group of adapter classes.
ADAPTERS_GROUP = "kazmax.adapters"
#: The entry-point group of option declarations.
OPTIONS_GROUP = "kazmax.options"


class InstallStatus(StrEnum):
    INSTALLED = "installed"
    ENABLED = "enabled"
    DISABLED = "disabled"
    INCOMPATIBLE = "incompatible"
    REMOVED = "removed"


@dataclass(frozen=True, slots=True)
class PluginManifest:
    """What a plugin declares about itself (``kazmax-plugin.toml`` in its package)."""

    name: str
    version: str
    #: A version specifier, such as ``>=0.4,<0.6``.
    kazmax_requires: str
    option_ids: tuple[str, ...]
    publisher: str = ""
    licence: str = ""
    homepage: str = ""
    #: A detached signature over the distribution, checked when signatures are required.
    signature: str | None = None


@dataclass(frozen=True, slots=True)
class PluginInstallation:
    name: str
    version: str
    status: InstallStatus
    installed_at: datetime
    option_ids: tuple[str, ...] = ()
    manifest_sha256: str = ""


class PluginRegistryPort(Port):
    """Which plugins each tenant has installed and enabled."""

    @abstractmethod
    async def record_install(
        self, ctx: Context, manifest: PluginManifest, *, manifest_sha256: str
    ) -> PluginInstallation:
        """Record that the tenant installed a plugin (disabled until enabled)."""

    @abstractmethod
    async def set_status(self, ctx: Context, name: str, status: InstallStatus) -> PluginInstallation:
        """Enable, disable, or mark a plugin incompatible or removed."""

    @abstractmethod
    async def get(self, ctx: Context, name: str) -> PluginInstallation | None:
        """One installation."""

    @abstractmethod
    async def list_installed(self, ctx: Context) -> list[PluginInstallation]:
        """Every plugin the tenant installed."""

    @abstractmethod
    async def enabled_option_ids(self, ctx: Context) -> frozenset[str]:
        """Option ids that enabled plugins provide to the tenant."""
