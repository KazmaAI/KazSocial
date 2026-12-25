"""``Idempotency-Key`` on the public API: the same request sent twice is answered once.

A key in use by a running request is answered 409; a key reused for a different request is refused;
a finished request's response is replayed.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import (
    ConfigError, DeliveryUnknown, KillSwitchEngaged, NotPermitted, NotWired, PolicyRefused,
    QuotaExceeded, RefusedBeforeEffect,
)
from kazsocial.modules.effects.ports import IdempotencyStorePort, ReserveState, StoredResponse

#: Failures that provably did nothing, so the same key may be tried again.
_DID_NOTHING = (
    ConfigError, KillSwitchEngaged, NotPermitted, NotWired, PolicyRefused, QuotaExceeded,
    RefusedBeforeEffect,
)

logger = logging.getLogger(__name__)


class IdempotencyService:
    """Wraps one API request in an idempotency key."""

    def __init__(self, store: IdempotencyStorePort) -> None:
        self._store = store

    async def run(
        self,
        ctx: Context,
        scope: str,
        key: str,
        request_digest: str,
        handler: Callable[[], Awaitable[StoredResponse]],
    ) -> StoredResponse:
        """Reserve *key*, run *handler* once, store and return its response; replay it afterwards.

        A handler that may have done something and failed keeps the key: it is
        not run again. An error with a ``did_nothing`` attribute set frees it too.
        """
        found = await self._store.reserve(ctx, scope, key, request_digest)
        if found.state is ReserveState.REPLAY:
            return found.response
        if found.state is ReserveState.MISMATCH:
            raise PolicyRefused(
                "This key was used for a different request. استُخدم هذا المفتاح لطلب آخر.",
                policy_id="effects.idempotency_mismatch",
            )
        if found.state is ReserveState.IN_PROGRESS:
            raise PolicyRefused(
                "A request with this key is running or did not finish. "
                "طلب بهذا المفتاح قيد التنفيذ أو لم يكتمل.",
                policy_id="effects.idempotency_in_progress",
            )
        try:
            response = await handler()
        except Exception as exc:
            if getattr(exc, "did_nothing", False) or (
                isinstance(exc, _DID_NOTHING) and not isinstance(exc, DeliveryUnknown)
            ):
                await self._store.release(ctx, scope, key)
            raise
        await self._store.complete(ctx, scope, key, response)
        return response
