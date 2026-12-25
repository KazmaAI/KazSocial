"""Effect journal statements for the Personal path."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.effects.ports import (
    OPEN_TRANSACTION_EFFECT, EffectId, EffectRecord, EffectStatus, JournalClaim, Reconciliation,
)


def _db(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


async def _refuse_open_transaction(adapter: object) -> None:
    """Refuse a journal write inside the caller's own transaction.

    There it is only a savepoint, which can be rolled back after the message
    has left. The record of a send must be durable before the send.
    """
    probe = getattr(_db(adapter), "in_transaction", None)
    if probe is None:
        return
    answer = probe()
    if hasattr(answer, "__await__"):
        answer = await answer
    if answer:
        raise ConfigError(OPEN_TRANSACTION_EFFECT)


def _record(row: dict) -> EffectRecord:
    return EffectRecord(
        id=EffectId(row["id"]),
        kind=str(row["kind"]),
        target=str(row["target"]),
        status=EffectStatus(str(row["status"])),
        idempotency_key=str(row["idempotency_key"]),
        attempt=int(row["attempt"]),
        created_at=row["created_at"],
        finished_at=row["finished_at"],
        external_id=row["external_id"],
        detail=str(row["detail"] or ""),
        started_at=row["started_at"],
    )


_STATUS = {
    Outcome.DONE: EffectStatus.DONE,
    Outcome.REFUSED: EffectStatus.REFUSED,
    Outcome.UNKNOWN: EffectStatus.UNKNOWN,
}


async def begin(adapter, ctx, intent, slot=None) -> JournalClaim:
    """Insert one running row. Only that insert may run the action.

    *slot* runs in the same transaction. It claims anything that must be held
    with the journal, and it inserts this row itself when it returns true.
    """
    await _refuse_open_transaction(adapter)
    fresh = new_id()

    async def work(session):
        if slot is not None:
            won, effect_id = await slot(session, fresh)
            target = fresh if won else effect_id
            row = None
            if target is not None:
                row = await session.fetch_one(
                    "select * from effect_journal where id = %s", (target,),
                )
            if row is None:
                row = await session.fetch_one(
                    "select * from effect_journal where idempotency_key = %s",
                    (intent.idempotency_key,),
                )
            record = None if row is None else _record(row)
            return JournalClaim(record, bool(won) and record is not None)
        row = await session.fetch_one(
            "insert into effect_journal (id, tenant_id, workspace_id, kind, target, "
            "idempotency_key, request_digest, status, summary, actor_kind, actor_id, "
            "deferred, started_at) "
            "values (%s, %s, %s, %s, %s, %s, %s, 'running', %s, %s, %s, %s, now()) "
            "on conflict (tenant_id, idempotency_key) do nothing returning *",
            (
                fresh, ctx.tenant_id, intent.workspace_id or ctx.workspace_id, intent.kind,
                intent.target, intent.idempotency_key, intent.request_digest, intent.summary,
                ctx.actor.kind.value, ctx.actor.id, intent.deferred,
            ),
        )
        if row is not None:
            return JournalClaim(_record(row), True)
        existing = await session.fetch_one(
            "select * from effect_journal where idempotency_key = %s",
            (intent.idempotency_key,),
        )
        return JournalClaim(None if existing is None else _record(existing), False)

    return await _db(adapter).transaction(ctx, work)


async def finish(adapter, ctx, effect_id, result: EffectResult) -> EffectRecord:
    await _refuse_open_transaction(adapter)
    status = _STATUS[result.outcome]
    finished = datetime.now(timezone.utc)

    async def work(session):
        await session.execute(
            "update effect_journal set status = %s, external_id = %s, detail = %s, "
            "finished_at = %s, platform_said = %s where id = %s "
            "and (status in ('pending', 'running') "
            "or (status = 'reconciled_absent' and finished_at is null and %s))",
            (status.value, result.external_id, result.detail, finished,
             result.platform_said, effect_id,
             status is not EffectStatus.REFUSED),
        )
        row = await session.fetch_one("select * from effect_journal where id = %s", (effect_id,))
        if row is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        return _record(row)

    return await _db(adapter).transaction(ctx, work)


async def renew(adapter, ctx, effect_id, *, attempt: int) -> bool:
    await _refuse_open_transaction(adapter)

    async def work(session):
        return await session.execute(
            "update effect_journal set started_at = clock_timestamp() "
            "where id = %s and status = 'running' and attempt = %s",
            (effect_id, attempt),
        )

    return await _db(adapter).transaction(ctx, work) == 1


async def refuse(adapter, ctx, effect_id, *, detail: str) -> EffectRecord:
    """A refusal that never reached the network: no finish time, so it can be reclaimed."""
    await _refuse_open_transaction(adapter)

    async def work(session):
        row = await session.fetch_one(
            "update effect_journal set status = 'refused', detail = %s "
            "where id = %s and status = 'running' returning *",
            (detail, effect_id),
        )
        if row is None:
            row = await session.fetch_one(
                "select * from effect_journal where id = %s", (effect_id,),
            )
        if row is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        return _record(row)

    return await _db(adapter).transaction(ctx, work)


async def reclaim(adapter, ctx, effect_id, *, reason: str) -> JournalClaim:
    """One atomic claim of an effect that provably did not happen.

    Only a refused row without a finish time, or a reconciled-absent row, is
    claimed. The attempt     count rises and the earlier detail is kept.
    """
    await _refuse_open_transaction(adapter)

    async def work(session):
        row = await session.fetch_one(
            "update effect_journal set status = 'running', attempt = attempt + 1, "
            "detail = case when detail = '' then %s else detail || ' ' || %s end, "
            "external_id = null, finished_at = null, reconciled_at = null, "
            "reconciled_by = null, started_at = now() "
            "where id = %s and (status = 'reconciled_absent' "
            "or (status = 'refused' and finished_at is null)) returning *",
            (reason, reason, effect_id),
        )
        if row is not None:
            return JournalClaim(_record(row), True)
        existing = await session.fetch_one(
            "select * from effect_journal where id = %s", (effect_id,),
        )
        return JournalClaim(None if existing is None else _record(existing), False)

    return await _db(adapter).transaction(ctx, work)


async def get(adapter, ctx, effect_id):
    async def work(session):
        row = await session.fetch_one("select * from effect_journal where id = %s", (effect_id,))
        return None if row is None else _record(row)

    return await _db(adapter).transaction(ctx, work)


async def find(adapter, ctx, idempotency_key: str):
    async def work(session):
        row = await session.fetch_one(
            "select * from effect_journal where idempotency_key = %s", (idempotency_key,),
        )
        return None if row is None else _record(row)

    return await _db(adapter).transaction(ctx, work)


async def list_unknown(adapter, ctx, *, older_than_s: float = 0.0, limit: int = 100):
    del older_than_s

    async def work(session):
        rows = await session.fetch_all(
            "select * from effect_journal where status = 'unknown' order by created_at limit %s",
            (limit,),
        )
        return [_record(row) for row in rows]

    return await _db(adapter).transaction(ctx, work)


async def resolve_by_person(
    adapter, ctx, effect_id, *, happened: bool, note: str,
) -> EffectRecord:
    """A member's finding about an unknown send. The database checks and records it."""

    async def work(session):
        row = await session.fetch_one(
            "select * from kazsocial_resolve_by_person(%s, %s, %s, %s, %s, %s)",
            (ctx.tenant_id, effect_id, ctx.actor.id, happened, note, ctx.trace_id),
        )
        return _record(row)

    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:
        state = getattr(exc, "sqlstate", None)
        said = getattr(getattr(exc, "diag", None), "message_primary", None) or ""
        if state == "42501":
            raise NotPermitted("effect.resolve") from None
        if state == "P0002":
            raise ConfigError(said) from None
        if state == "23514":
            raise PolicyRefused(said, policy_id="effects.resolve") from None
        raise


async def reconcile(adapter, ctx, effect_id, finding: Reconciliation) -> EffectRecord:
    if finding.happened is True:
        status = EffectStatus.RECONCILED_DONE
    elif finding.happened is False:
        status = EffectStatus.RECONCILED_ABSENT
    else:
        status = EffectStatus.UNKNOWN
    when = datetime.now(timezone.utc)

    async def work(session):
        current = await session.fetch_one(
            "select * from effect_journal where id = %s for update", (effect_id,),
        )
        if current is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        if str(current["status"]) not in ("pending", "running", "unknown"):
            return _record(current)
        await session.execute(
            "update effect_journal set status = %s, external_id = coalesce(%s, external_id), "
            "detail = %s, reconciled_at = %s, reconciled_by = %s "
            "where id = %s and status in ('pending', 'running', 'unknown')",
            (status.value, finding.external_id, finding.detail, when, finding.checked_by, effect_id),
        )
        row = await session.fetch_one("select * from effect_journal where id = %s", (effect_id,))
        return _record(row)

    return await _db(adapter).transaction(ctx, work)
