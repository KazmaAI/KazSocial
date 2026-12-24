"""Business-intelligence tools: datasets published, refreshed and embedded."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.analytics.ports import AnalyticsStorePort, BiConnectorPort, SavedViewId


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
