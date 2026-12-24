"""The effect journal and idempotency keys, in Postgres."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.effects.adapters import journal_sql
from kazsocial.modules.effects.ports import (
    EffectId,
    EffectIntent,
    EffectJournalPort,
    EffectRecord,
    IdempotencyStorePort,
    JournalClaim,
    Reconciliation,
    Reservation,
    StoredResponse,
)


class PostgresEffectJournal(Adapter, EffectJournalPort):
    """Effect journal in Postgres. The path's methods run; the rest raise NotWired.

    effect_journal rows with a unique (tenant_id, idempotency_key); the intent is committed before the
    action runs, and the outcome after it returns.
    """

    option_id = "effects.journal.postgres"

    async def in_transaction(self) -> bool:
        probe = getattr(self.config.get("database"), "in_transaction", None)
        if probe is None:
            return False
        answer = probe()
        if hasattr(answer, "__await__"):
            answer = await answer
        return bool(answer)

    async def begin(self, ctx: Context, intent: EffectIntent, slot=None) -> JournalClaim:
        return await journal_sql.begin(self, ctx, intent, slot)

    async def finish(self, ctx: Context, effect_id: EffectId, result: EffectResult) -> EffectRecord:
        return await journal_sql.finish(self, ctx, effect_id, result)

    async def renew(self, ctx: Context, effect_id: EffectId, *, attempt: int) -> bool:
        return await journal_sql.renew(self, ctx, effect_id, attempt=attempt)

    async def refuse(self, ctx: Context, effect_id: EffectId, *, detail: str) -> EffectRecord:
        return await journal_sql.refuse(self, ctx, effect_id, detail=detail)

    async def reclaim(self, ctx: Context, effect_id: EffectId, *, reason: str) -> JournalClaim:
        return await journal_sql.reclaim(self, ctx, effect_id, reason=reason)

    async def get(self, ctx: Context, effect_id: EffectId) -> EffectRecord | None:
        return await journal_sql.get(self, ctx, effect_id)

    async def find(self, ctx: Context, idempotency_key: str) -> EffectRecord | None:
        return await journal_sql.find(self, ctx, idempotency_key)

    async def list_unknown(
        self, ctx: Context, *, older_than_s: float = 0.0, limit: int = 100
    ) -> list[EffectRecord]:
        return await journal_sql.list_unknown(self, ctx, older_than_s=older_than_s, limit=limit)

    async def list_pending(self, ctx: Context, *, limit: int = 100) -> list[EffectRecord]:
        self._not_wired()

    async def resolve_by_person(
        self, ctx: Context, effect_id: EffectId, *, happened: bool, note: str
    ) -> EffectRecord:
        return await journal_sql.resolve_by_person(
            self, ctx, effect_id, happened=happened, note=note,
        )

    async def reconcile(self, ctx: Context, effect_id: EffectId, finding: Reconciliation) -> EffectRecord:
        return await journal_sql.reconcile(self, ctx, effect_id, finding)

    async def abandon(self, ctx: Context, effect_id: EffectId, *, reason: str) -> EffectRecord:
        self._not_wired()

    async def tenants_with_unknown(self) -> list[TenantId]:
        self._not_wired()


class PostgresIdempotencyStore(Adapter, IdempotencyStorePort):
    """Idempotency keys in Postgres. Stub: every method raises NotWired.

    idempotency_keys rows claimed with INSERT ... ON CONFLICT DO NOTHING; the stored response is replayed
    for the same request and refused for a different one.
    """

    option_id = "effects.idempotency.postgres"

    async def reserve(
        self, ctx: Context, scope: str, key: str, request_digest: str, *, ttl_s: float = 86400.0
    ) -> Reservation:
        self._not_wired()

    async def complete(self, ctx: Context, scope: str, key: str, response: StoredResponse) -> None:
        self._not_wired()

    async def release(self, ctx: Context, scope: str, key: str) -> None:
        self._not_wired()

    async def purge_expired(self, ctx: Context) -> int:
        self._not_wired()
