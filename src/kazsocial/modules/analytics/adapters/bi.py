"""Business-intelligence tools.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.analytics.ports import BiConnectorPort, ExportTable, SavedViewId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import ProviderHealth


class PowerBiConnector(Adapter, BiConnectorPort):
    """Power BI. Stub: every method raises NotWired.

    The Power BI REST API (push datasets, refresh, embed tokens) or Microsoft Fabric.
    """

    option_id = "analytics.bi.power_bi"

    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        self._not_wired()

    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        self._not_wired()

    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        self._not_wired()

    async def check_bi(self, ctx: Context) -> ProviderHealth:
        self._not_wired()


class LookerConnector(Adapter, BiConnectorPort):
    """Looker. Stub: every method raises NotWired.

    The Looker API 4.0 (signed embed URLs) over the SQL views.
    """

    option_id = "analytics.bi.looker"

    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        self._not_wired()

    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        self._not_wired()

    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        self._not_wired()

    async def check_bi(self, ctx: Context) -> ProviderHealth:
        self._not_wired()


class TableauConnector(Adapter, BiConnectorPort):
    """Tableau. Stub: every method raises NotWired.

    The Tableau REST API and Hyper API, connected-app embedding.
    """

    option_id = "analytics.bi.tableau"

    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        self._not_wired()

    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        self._not_wired()

    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        self._not_wired()

    async def check_bi(self, ctx: Context) -> ProviderHealth:
        self._not_wired()


class MetabaseConnector(Adapter, BiConnectorPort):
    """Metabase. Stub: every method raises NotWired.

    The Metabase API and signed static embedding.
    """

    option_id = "analytics.bi.metabase"

    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        self._not_wired()

    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        self._not_wired()

    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        self._not_wired()

    async def check_bi(self, ctx: Context) -> ProviderHealth:
        self._not_wired()


class SupersetConnector(Adapter, BiConnectorPort):
    """Apache Superset. Stub: every method raises NotWired.

    The Superset REST API and guest tokens for embedding.
    """

    option_id = "analytics.bi.superset"

    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        self._not_wired()

    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        self._not_wired()

    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        self._not_wired()

    async def check_bi(self, ctx: Context) -> ProviderHealth:
        self._not_wired()


class SqlViewsConnector(Adapter, BiConnectorPort):
    """Read-only SQL views. Stub: every method raises NotWired.

    Pseudonymised read-only views in Postgres under row security, for any tool that speaks SQL.
    """

    option_id = "analytics.bi.sql_views"

    async def publish_dataset(self, ctx: Context, name: str, table: ExportTable) -> EffectResult:
        self._not_wired()

    async def refresh_dataset(self, ctx: Context, name: str) -> EffectResult:
        self._not_wired()

    async def embed_url(self, ctx: Context, view_id: SavedViewId, viewer: MemberId) -> str:
        self._not_wired()

    async def check_bi(self, ctx: Context) -> ProviderHealth:
        self._not_wired()
