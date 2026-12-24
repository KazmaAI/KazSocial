"""Health, readiness and liveness."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.observability.ports import HealthProbePort, HealthResult


class BuiltinHealthProbe(Adapter, HealthProbePort):
    """Health, readiness and liveness probes. Stub: every method raises NotWired.

    Checks the database, pending migrations, the vault, the cache, the object store and the event loop's
    lag; served at /healthz, /readyz and /livez.
    """

    option_id = "observability.health.builtin"

    async def liveness(self) -> HealthResult:
        self._not_wired()

    async def readiness(self) -> list[HealthResult]:
        self._not_wired()

    async def run_checks(self) -> list[HealthResult]:
        self._not_wired()

    async def record(self, ctx: Context, result: HealthResult) -> None:
        self._not_wired()

    async def tenant_checks(self, ctx: Context) -> list[HealthResult]:
        self._not_wired()
