"""Security events in Postgres."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import SecurityEvent, SecurityEventKind, SecurityEventPort


class PostgresSecurityEvents(Adapter, SecurityEventPort):
    """Security events in Postgres. Stub: every method raises NotWired.

    security_events rows, masked before writing; events with no tenant yet go under the platform tenant.
    """

    option_id = "security.events.postgres"

    async def record(self, ctx: Context, event: SecurityEvent) -> UUID:
        self._not_wired()

    async def record_unbound(self, event: SecurityEvent) -> UUID:
        self._not_wired()

    async def list_events(
        self, ctx: Context, *, since: datetime, kinds: Sequence[SecurityEventKind] = (), limit: int = 100
    ) -> list[SecurityEvent]:
        self._not_wired()

    async def count(self, ctx: Context, kind: SecurityEventKind, *, since: datetime) -> int:
        self._not_wired()
