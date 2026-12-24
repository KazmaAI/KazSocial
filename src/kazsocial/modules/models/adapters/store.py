"""The tenant's model providers, routes, usage and budgets, in Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
    BudgetStatus,
    ModelBudget,
    ModelBudgetId,
    ModelProviderConfig,
    ModelProviderId,
    ModelRole,
    ModelRoute,
    ModelRouteId,
    ModelStorePort,
    ModelUsageRecord,
    SpendReservationId,
    UsageGrouping,
    UsageTotal,
)


class PostgresModelStore(Adapter, ModelStorePort):
    """Model settings and usage in Postgres. Stub: every method raises NotWired.

    model_providers, model_routes, model_usage and model_budgets, through the platform's
    DatabasePort (kazsocial.modules.storage.ports), under row security.
    """

    option_id = "model.store.postgres"

    async def providers(self, ctx: Context) -> tuple[ModelProviderConfig, ...]:
        self._not_wired()

    async def save_provider(self, ctx: Context, provider: ModelProviderConfig) -> ModelProviderId:
        self._not_wired()

    async def remove_provider(self, ctx: Context, provider_id: ModelProviderId) -> None:
        self._not_wired()

    async def routes(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ModelRoute, ...]:
        self._not_wired()

    async def save_route(self, ctx: Context, route: ModelRoute) -> ModelRouteId:
        self._not_wired()

    async def remove_route(self, ctx: Context, route_id: ModelRouteId) -> None:
        self._not_wired()

    async def record_usage(self, ctx: Context, record: ModelUsageRecord) -> None:
        self._not_wired()

    async def usage_totals(
        self, ctx: Context, start: datetime, end: datetime, group_by: UsageGrouping
    ) -> tuple[UsageTotal, ...]:
        self._not_wired()

    async def budgets(self, ctx: Context) -> tuple[ModelBudget, ...]:
        self._not_wired()

    async def save_budget(self, ctx: Context, budget: ModelBudget) -> ModelBudgetId:
        self._not_wired()

    async def budget_status(self, ctx: Context, budget_id: ModelBudgetId) -> BudgetStatus:
        self._not_wired()

    async def reserve_spend(self, ctx: Context, role: ModelRole | None, micros: int) -> SpendReservationId:
        self._not_wired()

    async def settle_spend(self, ctx: Context, reservation_id: SpendReservationId, micros: int) -> None:
        self._not_wired()
