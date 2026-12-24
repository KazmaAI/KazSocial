"""Prometheus metrics."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.observability.ports import MetricKind, MetricsPort


class PrometheusMetrics(Adapter, MetricsPort):
    """Prometheus metrics endpoint. Stub: every method raises NotWired.

    A prometheus-client registry exposed at /metrics in the text exposition format; multiprocess mode for
    several workers.
    """

    option_id = "observability.metrics.prometheus"

    async def increment(
        self, ctx: Context, name: str, value: float = 1.0, labels: Mapping[str, str] | None = None
    ) -> None:
        self._not_wired()

    async def observe(
        self, ctx: Context, name: str, value: float, labels: Mapping[str, str] | None = None
    ) -> None:
        self._not_wired()

    async def gauge(
        self, ctx: Context, name: str, value: float, labels: Mapping[str, str] | None = None
    ) -> None:
        self._not_wired()

    async def record_system(
        self, name: str, value: float, kind: MetricKind, labels: Mapping[str, str] | None = None
    ) -> None:
        self._not_wired()

    async def exposition(self) -> bytes:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()
