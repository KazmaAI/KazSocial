"""Options of the observability module.

Moved from ``kazmax/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_M = "observability"

OPTIONS: tuple[Option, ...] = (
    # --- observability --------------------------------------------------------------------------------------
    Option(
        "observability.alerts.catalogue", _M,
        B("Bilingual alert catalogue", "فهرس التنبيهات باللغتين"),
        "py:kazmax.modules.observability.ports:ALERT_CATALOGUE",
        status=Status.WIRED,
    ),
    Option(
        "observability.alerts.firings", _M, B("Alert history", "سجل التنبيهات"),
        "table:alert_firings",
    ),
    Option(
        "observability.alerts.postgres", _M,
        B("Alert history in Postgres", "سجل التنبيهات في بوستغريس"),
        "py:kazmax.modules.observability.adapters.alerts:PostgresAlerts",
        requires=("storage.postgres",),
    ),
    Option(
        "observability.errors.log", _M, B("Errors to the log only", "الأخطاء في السجل فقط"),
        "py:kazmax.modules.observability.adapters.errors:LogOnlyErrorTracker",
    ),
    Option(
        "observability.errors.sentry", _M,
        B("Sentry error tracking", "تتبع الأخطاء عبر Sentry"),
        "py:kazmax.modules.observability.adapters.errors:SentryErrorTracker",
    ),
    Option(
        "observability.health.builtin", _M,
        B("Health, readiness and liveness probes", "فحوص السلامة والجاهزية والحيوية"),
        "py:kazmax.modules.observability.adapters.health:BuiltinHealthProbe",
    ),
    Option(
        "observability.health.liveness", _M, B("Liveness probe", "فحص الحيوية"),
        "py:kazmax.modules.observability.ports:HealthProbePort.liveness",
    ),
    Option(
        "observability.health.readiness", _M, B("Readiness probe", "فحص الجاهزية"),
        "py:kazmax.modules.observability.ports:HealthProbePort.readiness",
    ),
    Option(
        "observability.health.records", _M, B("Health check records", "سجلات فحوص السلامة"),
        "table:health_checks",
    ),
    Option(
        "observability.logs.json", _M, B("JSON logs", "سجلات بصيغة JSON"),
        "py:kazmax.modules.observability.adapters.logs:JsonLogging",
    ),
    Option(
        "observability.logs.otlp", _M,
        B("OpenTelemetry logs (OTLP)", "سجلات OpenTelemetry (OTLP)"),
        "py:kazmax.modules.observability.adapters.logs:OtlpLogging",
    ),
    Option(
        "observability.logs.text", _M,
        B("Plain-text logs (development)", "سجلات نصية (للتطوير)"),
        "py:kazmax.modules.observability.adapters.logs:TextLogging",
    ),
    Option(
        "observability.metrics.endpoint", _M,
        B("The /metrics endpoint", "نقطة المقاييس /metrics"),
        "py:kazmax.modules.observability.ports:MetricsPort.exposition",
    ),
    Option(
        "observability.metrics.none", _M, B("No metrics", "دون مقاييس"),
        "py:kazmax.modules.observability.adapters.noop:NoMetrics",
    ),
    Option(
        "observability.metrics.otel", _M, B("OpenTelemetry metrics", "مقاييس OpenTelemetry"),
        "py:kazmax.modules.observability.adapters.otel:OtelMetrics",
    ),
    Option(
        "observability.metrics.prometheus", _M,
        B("Prometheus metrics endpoint", "نقطة مقاييس Prometheus"),
        "py:kazmax.modules.observability.adapters.prometheus:PrometheusMetrics",
    ),
    Option(
        "observability.trace_context", _M,
        B("Trace context propagation", "تمرير سياق التتبع"),
        "py:kazmax.modules.observability.ports:TracingPort.inject",
    ),
    Option(
        "observability.traces.none", _M, B("No tracing", "دون تتبع"),
        "py:kazmax.modules.observability.adapters.noop:NoTracing",
    ),
    Option(
        "observability.traces.otel", _M, B("OpenTelemetry traces", "تتبعات OpenTelemetry"),
        "py:kazmax.modules.observability.adapters.otel:OtelTracing",
    ),
)
