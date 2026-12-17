"""Effect journal statements for the Personal path."""

from __future__ import annotations

from datetime import datetime, timezone

from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import ConfigError
from kazmax.kernel.ids import new_id
from kazmax.modules.effects.ports import EffectId, EffectRecord, EffectStatus, Reconciliation


def _db(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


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
    )


_STATUS = {
    Outcome.DONE: EffectStatus.DONE,
    Outcome.REFUSED: EffectStatus.REFUSED,
    Outcome.UNKNOWN: EffectStatus.UNKNOWN,
}


async def begin(adapter, ctx, intent) -> EffectRecord:
    fresh = new_id()

    async def work(session):
        await session.execute(
            "insert into effect_journal (id, tenant_id, workspace_id, kind, target, "
            "idempotency_key, request_digest, status, summary, actor_kind, actor_id, deferred) "
            "values (%s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s, %s, %s) "
            "on conflict (tenant_id, idempotency_key) do nothing",
            (
                fresh, ctx.tenant_id, intent.workspace_id or ctx.workspace_id, intent.kind,
                intent.target, intent.idempotency_key, intent.request_digest, intent.summary,
                ctx.actor.kind.value, ctx.actor.id, intent.deferred,
            ),
        )
        row = await session.fetch_one(
            "select * from effect_journal where idempotency_key = %s",
            (intent.idempotency_key,),
        )
        return _record(row)

    return await _db(adapter).transaction(ctx, work)


async def finish(adapter, ctx, effect_id, result: EffectResult) -> EffectRecord:
    status = _STATUS[result.outcome]
    finished = datetime.now(timezone.utc)

    async def work(session):
        await session.execute(
            "update effect_journal set status = %s, external_id = %s, detail = %s, "
            "finished_at = %s where id = %s and status = 'pending'",
            (status.value, result.external_id, result.detail, finished, effect_id),
        )
        row = await session.fetch_one("select * from effect_journal where id = %s", (effect_id,))
        if row is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        return _record(row)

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


async def reconcile(adapter, ctx, effect_id, finding: Reconciliation) -> EffectRecord:
    if finding.happened is True:
        status = EffectStatus.RECONCILED_DONE
    elif finding.happened is False:
        status = EffectStatus.RECONCILED_ABSENT
    else:
        status = EffectStatus.UNKNOWN
    when = datetime.now(timezone.utc)

    async def work(session):
        await session.execute(
            "update effect_journal set status = %s, external_id = coalesce(%s, external_id), "
            "detail = %s, reconciled_at = %s, reconciled_by = %s where id = %s",
            (status.value, finding.external_id, finding.detail, when, finding.checked_by, effect_id),
        )
        row = await session.fetch_one("select * from effect_journal where id = %s", (effect_id,))
        if row is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        return _record(row)

    return await _db(adapter).transaction(ctx, work)
