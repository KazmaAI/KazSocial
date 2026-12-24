"""Plugin installation records, in Postgres."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.plugins.ports import (
    InstallStatus, PluginInstallation, PluginManifest, PluginRegistryPort,
)


class PostgresPluginRegistry(Adapter, PluginRegistryPort):
    """Plugin installations in Postgres. Stub: every method raises NotWired.

    plugin_installations rows per tenant, with the manifest's SHA-256.
    """

    option_id = "plugins.registry.postgres"

    async def record_install(
        self, ctx: Context, manifest: PluginManifest, *, manifest_sha256: str
    ) -> PluginInstallation:
        self._not_wired()

    async def set_status(self, ctx: Context, name: str, status: InstallStatus) -> PluginInstallation:
        self._not_wired()

    async def get(self, ctx: Context, name: str) -> PluginInstallation | None:
        self._not_wired()

    async def list_installed(self, ctx: Context) -> list[PluginInstallation]:
        self._not_wired()

    async def enabled_option_ids(self, ctx: Context) -> frozenset[str]:
        self._not_wired()
