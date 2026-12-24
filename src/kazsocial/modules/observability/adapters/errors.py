"""Error tracking."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.observability.ports import ErrorTrackerPort


class SentryErrorTracker(Adapter, ErrorTrackerPort):
    """Sentry error tracking. Stub: every method raises NotWired.

    sentry-sdk with a before_send hook that masks by key and by value; works with self-hosted Sentry and
    GlitchTip.
    """

    option_id = "observability.errors.sentry"

    async def capture(
        self, ctx: Context, error: BaseException, *, extras: Mapping[str, object] | None = None
    ) -> str | None:
        self._not_wired()

    async def capture_system(
        self, error: BaseException, *, extras: Mapping[str, object] | None = None
    ) -> str | None:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()


class LogOnlyErrorTracker(Adapter, ErrorTrackerPort):
    """Errors to the log only. Stub: every method raises NotWired.

    A masked log record with the error's type and a safe code; no outside service.
    """

    option_id = "observability.errors.log"

    async def capture(
        self, ctx: Context, error: BaseException, *, extras: Mapping[str, object] | None = None
    ) -> str | None:
        self._not_wired()

    async def capture_system(
        self, error: BaseException, *, extras: Mapping[str, object] | None = None
    ) -> str | None:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()
