"""Business-intelligence tools: datasets published, refreshed and embedded."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import MemberId
from kazmax.modules.analytics.ports import AnalyticsStorePort, BiConnectorPort, SavedViewId


class BiService:
    """Sends analytics to the tenant's BI tools."""

    def __init__(self, connectors: Mapping[str, BiConnectorPort], store: AnalyticsStorePort) -> None:
        self._connectors = connectors
        self._store = store

    async def publish(self, ctx: Context, tool: str, view_id: SavedViewId) -> EffectResult:
        """Push a saved view's data to a BI tool, pseudonymised."""
        not_wired("analytics.bi.publish")

    async def refresh(self, ctx: Context, tool: str, name: str) -> EffectResult:
        """Ask a BI tool to refresh a dataset."""
        not_wired("analytics.bi.refresh")

    async def embed(self, ctx: Context, tool: str, view_id: SavedViewId, viewer: MemberId) -> str:
        """A short-lived link that shows a BI view in the admin app."""
        not_wired("analytics.bi.embed")
