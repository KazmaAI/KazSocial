"""``Idempotency-Key`` on the public API: the same request sent twice is answered once.

A key in use by a running request is answered 409; a key reused for a different request is refused;
a finished request's response is replayed.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.effects.ports import IdempotencyStorePort, StoredResponse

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
        """Reserve *key*, run *handler* once, store and return its response; replay it afterwards."""
        not_wired("effects.api_idempotency")
