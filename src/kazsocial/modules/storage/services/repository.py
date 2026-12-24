"""The base of every Postgres store: one transaction per unit of work, bound to its tenant.

Every transaction runs :data:`~kazsocial.modules.storage.ports.TENANT_BIND_SQL` first, with ``ctx.tenant_id``,
so
row-level security limits every statement to that tenant. The setting is local to the transaction; a
pooled connection never carries it into the next one, and a statement run with no tenant bound fails
instead of reading another organisation's rows.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.storage.ports import TENANT_BIND_SQL, DatabasePort, Isolation, Session

logger = logging.getLogger(__name__)

T = TypeVar("T")

__all__ = ["TENANT_BIND_SQL", "Repository"]


class Repository:
    """Subclass per table group; every method takes ``ctx`` and runs through :meth:`transaction`."""

    def __init__(self, db: DatabasePort) -> None:
        self._db = db

    async def transaction(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        read_only: bool = False,
        isolation: Isolation = Isolation.READ_COMMITTED,
    ) -> T:
        """Run *work* in one transaction whose first statement binds ``ctx.tenant_id``."""
        not_wired("storage.tenant_transactions")

    async def read(self, ctx: Context, work: Callable[[Session], Awaitable[T]]) -> T:
        """Run read-only *work*, on a fresh-enough replica when there is one."""
        not_wired("storage.tenant_transactions")
