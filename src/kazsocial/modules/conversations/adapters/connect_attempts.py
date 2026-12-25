"""The sign-in state, bound to the member and the browser session.

The platform's own state is kept only as a hash. It is used once. A different
member or a different session is refused and the row stays unused.
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import new_id


def _digest(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


class MemoryConnectAttempts:
    """The same rules, in the process. Tests use it. One process only."""

    def __init__(self) -> None:
        self._rows: dict[tuple, dict] = {}
        self._lock = asyncio.Lock()

    async def begin(self, ctx: Context, state: str, member_id, session_id, expires_at: datetime) -> None:
        async with self._lock:
            self._rows[(ctx.tenant_id, _digest(state))] = {
                "member": member_id, "session": session_id,
                "expires": expires_at, "used": False,
            }

    async def claim(self, ctx: Context, state: str, member_id, session_id, now: datetime) -> str:
        async with self._lock:
            row = self._rows.get((ctx.tenant_id, _digest(state)))
            if row is None:
                return "unknown"
            if row["used"]:
                return "used"
            if row["expires"] <= now:
                return "expired"
            if row["member"] != member_id:
                return "other_member"
            if row["session"] != session_id:
                return "other_session"
            row["used"] = True
            return "ok"


class PostgresConnectAttempts:
    """The rows in ``conv_connect_attempts``. The database clock decides expiry."""

    def __init__(self, database) -> None:
        self.database = database

    async def begin(self, ctx: Context, state: str, member_id, session_id, expires_at: datetime) -> None:
        digest = _digest(state)

        async def work(session):
            await session.execute(
                "insert into conv_connect_attempts "
                "(id, tenant_id, state_hash, member_id, session_id, expires_at) "
                "values (%s, %s, %s, %s, %s, %s)",
                (new_id(), ctx.tenant_id, digest, member_id, session_id, expires_at),
            )

        await self.database.transaction(ctx, work)

    async def claim(self, ctx: Context, state: str, member_id, session_id, now: datetime) -> str:
        del now
        digest = _digest(state)

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_claim_connect_attempt(%s, %s, %s, %s)",
                (ctx.tenant_id, digest, member_id, session_id),
            )

        return str(await self.database.transaction(ctx, work))
