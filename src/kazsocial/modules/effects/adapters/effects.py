"""The effect journal and idempotency keys, in Postgres."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId, new_id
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
    ReserveState,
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
    """Idempotency keys in Postgres.

    A row is claimed by an insert; the stored response is replayed for the same
    request and refused for a different one. A key whose request never finished
    stays in progress until it expires, since what it did is not known.
    """

    option_id = "effects.idempotency.postgres"

    async def _transaction(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The store has no database. المخزن بلا قاعدة بيانات.")
        return await database.transaction(ctx, work)

    async def reserve(
        self, ctx: Context, scope: str, key: str, request_digest: str, *, ttl_s: float = 86400.0
    ) -> Reservation:
        async def work(session):
            claimed = await session.fetch_one(
                "insert into idempotency_keys as k "
                "(id, tenant_id, scope, key, request_digest, expires_at) "
                "values (%s, %s, %s, %s, %s, now() + make_interval(secs => %s)) "
                "on conflict (tenant_id, scope, key) do update set "
                "request_digest = excluded.request_digest, state = 'in_progress', "
                "response_status = null, response_body = null, response_content_type = null, "
                "expires_at = excluded.expires_at where k.expires_at <= now() returning k.id",
                (new_id(), ctx.tenant_id, scope, key, request_digest, ttl_s),
            )
            if claimed is not None:
                return Reservation(ReserveState.NEW)
            row = await session.fetch_one(
                "select request_digest, state, response_status, response_body, "
                "response_content_type from idempotency_keys "
                "where tenant_id = %s and scope = %s and key = %s",
                (ctx.tenant_id, scope, key),
            )
            if row is None:
                return Reservation(ReserveState.IN_PROGRESS)
            if row["request_digest"] != request_digest:
                return Reservation(ReserveState.MISMATCH)
            if row["state"] != "completed":
                return Reservation(ReserveState.IN_PROGRESS)
            return Reservation(ReserveState.REPLAY, StoredResponse(
                row["response_status"], bytes(row["response_body"] or b""),
                row["response_content_type"] or "application/json",
            ))

        return await self._transaction(ctx, work)

    async def complete(self, ctx: Context, scope: str, key: str, response: StoredResponse) -> None:
        async def work(session):
            await session.execute(
                "update idempotency_keys set state = 'completed', response_status = %s, "
                "response_body = %s, response_content_type = %s "
                "where tenant_id = %s and scope = %s and key = %s",
                (response.status_code, response.body, response.content_type,
                 ctx.tenant_id, scope, key),
            )

        await self._transaction(ctx, work)

    async def release(self, ctx: Context, scope: str, key: str) -> None:
        async def work(session):
            await session.execute(
                "delete from idempotency_keys where tenant_id = %s and scope = %s and key = %s "
                "and state = 'in_progress'",
                (ctx.tenant_id, scope, key),
            )

        await self._transaction(ctx, work)

    async def purge_expired(self, ctx: Context) -> int:
        async def work(session):
            return await session.fetch_all(
                "delete from idempotency_keys where tenant_id = %s and expires_at <= now() "
                "returning id",
                (ctx.tenant_id,),
            )

        return len(await self._transaction(ctx, work))
