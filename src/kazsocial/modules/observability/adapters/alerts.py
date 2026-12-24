"""Alert firings in Postgres."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.observability.ports import AlertFiring, AlertPort


class PostgresAlerts(Adapter, AlertPort):
    """Alert history in Postgres. Stub: every method raises NotWired.

    alert_firings rows de-duplicated by fingerprint; people are told through notification_rules.
    """

    option_id = "observability.alerts.postgres"

    async def fire(
        self,
        ctx: Context,
        alert_id: str,
        *,
        fingerprint: str = "",
        details: Mapping[str, object] | None = None,
    ) -> AlertFiring:
        self._not_wired()

    async def resolve(self, ctx: Context, alert_id: str, *, fingerprint: str = "") -> None:
        self._not_wired()

    async def acknowledge(self, ctx: Context, alert_id: str, *, fingerprint: str = "") -> None:
        self._not_wired()

    async def firing(self, ctx: Context) -> list[AlertFiring]:
        self._not_wired()

    async def fire_platform(
        self, alert_id: str, *, fingerprint: str = "", details: Mapping[str, object] | None = None
    ) -> AlertFiring:
        self._not_wired()

    async def resolve_platform(self, alert_id: str, *, fingerprint: str = "") -> None:
        self._not_wired()
