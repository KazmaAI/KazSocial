"""Log output: JSON, plain text and OpenTelemetry."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.observability.ports import LoggingPort


class JsonLogging(Adapter, LoggingPort):
    """JSON logs. Stub: every method raises NotWired.

    The standard library's logging with a JSON formatter and a masking filter (by key and by value); one
    line per record, with tenant, workspace and trace fields; a queue handler keeps writes off the event
    loop.
    """

    option_id = "observability.logs.json"

    async def install(self, *, level: str = "INFO", service: str = "kazsocial") -> None:
        self._not_wired()

    async def bind(self, ctx: Context) -> dict[str, str]:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()


class TextLogging(Adapter, LoggingPort):
    """Plain-text logs (development). Stub: every method raises NotWired.

    Human-readable console logs, masked the same way.
    """

    option_id = "observability.logs.text"

    async def install(self, *, level: str = "INFO", service: str = "kazsocial") -> None:
        self._not_wired()

    async def bind(self, ctx: Context) -> dict[str, str]:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()


class OtlpLogging(Adapter, LoggingPort):
    """OpenTelemetry logs (OTLP). Stub: every method raises NotWired.

    OTLP log export over gRPC or HTTP through opentelemetry-sdk.
    """

    option_id = "observability.logs.otlp"

    async def install(self, *, level: str = "INFO", service: str = "kazsocial") -> None:
        self._not_wired()

    async def bind(self, ctx: Context) -> dict[str, str]:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()
