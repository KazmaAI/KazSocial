"""Observability turned off."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.observability.ports import MetricKind, MetricsPort, SpanRef, TracingPort


class NoTracing(Adapter, TracingPort):
    """No tracing. Stub: every method raises NotWired.

    Discards spans.
    """

    option_id = "observability.traces.none"

    async def start_span(
        self, ctx: Context, name: str, attributes: Mapping[str, object] | None = None
    ) -> SpanRef:
        self._not_wired()

    async def end_span(self, ctx: Context, span: SpanRef, *, error_code: str | None = None) -> None:
        self._not_wired()

    async def inject(self, headers: dict[str, str]) -> None:
        self._not_wired()

    async def extract(self, headers: Mapping[str, str]) -> str | None:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()


class NoMetrics(Adapter, MetricsPort):
    """No metrics. Stub: every method raises NotWired.

    Discards measurements.
    """

    option_id = "observability.metrics.none"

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
