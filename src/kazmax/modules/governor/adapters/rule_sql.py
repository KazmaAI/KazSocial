"""Governor rows for the Personal path: decisions, circuits and the stop switch."""

from __future__ import annotations

from datetime import datetime, timezone

from kazmax.kernel.errors import ConfigError
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.ids import new_id
from kazmax.modules.governor.ports import (
    CheckStep,
    Circuit,
    CircuitId,
    CircuitMode,
    ClosedResponse,
    Decision,
    DecisionId,
    KillScope,
    KillSwitch,
    KillSwitchId,
    Outcome,
    TrustLevel,
    UseKind,
)


def _db(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _decision(row: dict) -> Decision:
    reason = None
    if row["reason_en"] and row["reason_ar"]:
        reason = Bilingual(str(row["reason_en"]), str(row["reason_ar"]))
    return Decision(
        id=DecisionId(row["id"]),
        action=str(row["action"]),
        account_id=row["account_id"],
        outcome=Outcome(str(row["outcome"])),
        decided_at=row["decided_at"],
        step=CheckStep(str(row["step"])) if row["step"] else None,
        reason=reason,
        use=UseKind(str(row["use"])) if row["use"] else None,
        interaction_id=row["interaction_id"],
        person_id=row["person_id"],
        approval_request_id=row["approval_request_id"],
        floor_ids=tuple(row["floor_ids"] or ()),
        draft_id=row["draft_id"],
        draft_version=row["draft_version"],
        content_digest=str(row["content_digest"] or ""),
    )


async def record_decision(adapter, ctx, decision: Decision) -> DecisionId:
    reason_en = decision.reason.en if decision.reason else None
    reason_ar = decision.reason.ar if decision.reason else None

    async def work(session):
        await session.execute(
            "insert into governor_decisions (id, tenant_id, action, account_id, outcome, "
            "decided_at, step, reason_en, reason_ar, use, interaction_id, person_id, "
            "approval_request_id, floor_ids, draft_id, draft_version, content_digest) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                decision.id, ctx.tenant_id, decision.action, decision.account_id,
                decision.outcome.value, decision.decided_at,
                decision.step.value if decision.step else None, reason_en, reason_ar,
                decision.use.value if decision.use else None, decision.interaction_id,
                decision.person_id, decision.approval_request_id, list(decision.floor_ids),
                decision.draft_id, decision.draft_version, decision.content_digest,
            ),
        )
        return decision.id

    return await _db(adapter).transaction(ctx, work)


async def get_decision(adapter, ctx, decision_id: DecisionId) -> Decision:
    async def work(session):
        row = await session.fetch_one(
            "select * from governor_decisions where id = %s", (decision_id,),
        )
        if row is None:
            raise ConfigError("The decision is not stored. القرار غير مسجّل.")
        return _decision(row)

    return await _db(adapter).transaction(ctx, work)


def _circuit(row: dict) -> Circuit:
    return Circuit(
        id=CircuitId(row["id"]),
        account_id=row["account_id"],
        use=UseKind(str(row["use"])),
        mode=CircuitMode(str(row["mode"])),
        trust=TrustLevel(str(row["trust"])),
        allowed_people=tuple(row["allowed_person_ids"] or ()),
        allowed_lists=tuple(row["allowed_lists"] or ()),
        allowed_tags=tuple(row["allowed_tags"] or ()),
        members_allowed=bool(row["members_allowed"]),
        closed_response=ClosedResponse(str(row["closed_response"])),
        per_person_per_day=row["per_person_per_day"],
        archived=bool(row["archived"]),
    )


async def circuits(adapter, ctx, account_id) -> tuple[Circuit, ...]:
    async def work(session):
        rows = await session.fetch_all(
            "select * from governor_circuits where account_id = %s and not archived",
            (account_id,),
        )
        return tuple(_circuit(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


async def save_circuit(adapter, ctx, circuit: Circuit) -> CircuitId:
    async def work(session):
        await session.execute(
            "insert into governor_circuits (id, tenant_id, account_id, use, mode, trust, "
            "allowed_person_ids, allowed_lists, allowed_tags, members_allowed, closed_response, "
            "per_person_per_day, archived) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, use) do update set "
            "mode = excluded.mode, trust = excluded.trust, "
            "allowed_person_ids = excluded.allowed_person_ids, archived = excluded.archived",
            (
                circuit.id, ctx.tenant_id, circuit.account_id, circuit.use.value, circuit.mode.value,
                circuit.trust.value, list(circuit.allowed_people), list(circuit.allowed_lists),
                list(circuit.allowed_tags), circuit.members_allowed, circuit.closed_response.value,
                circuit.per_person_per_day, circuit.archived,
            ),
        )
        return circuit.id

    return await _db(adapter).transaction(ctx, work)


def _switch(row: dict) -> KillSwitch:
    return KillSwitch(
        id=KillSwitchId(row["id"]),
        scope=KillScope(str(row["scope"])),
        engaged=bool(row["engaged"]),
        reason=str(row["reason"] or ""),
        engaged_by=row["engaged_by"],
        at=row["engaged_at"] or row["created_at"],
        scope_id=row["scope_id"],
    )


def _scope_id(ctx, scope: KillScope, scope_id):
    if scope_id is not None:
        return scope_id
    if scope in (KillScope.TENANT, KillScope.AUTONOMOUS):
        return ctx.tenant_id
    raise ConfigError("The stop switch needs the row it covers. مفتاح الإيقاف يحتاج إلى نطاقه.")


async def engage(adapter, ctx, scope: KillScope, reason: str, *, scope_id=None, action=None):
    del action
    covered = _scope_id(ctx, scope, scope_id)
    now = datetime.now(timezone.utc)
    switch_id = new_id()

    async def work(session):
        row = await session.fetch_one(
            "insert into kill_switches (id, tenant_id, scope, scope_id, engaged, reason, engaged_at) "
            "values (%s, %s, %s, %s, true, %s, %s) "
            "on conflict (tenant_id, scope, scope_id) do update set "
            "engaged = true, reason = excluded.reason, engaged_at = excluded.engaged_at "
            "returning *",
            (switch_id, ctx.tenant_id, scope.value, covered, reason, now),
        )
        return _switch(row)

    return await _db(adapter).transaction(ctx, work)


async def release(adapter, ctx, switch_id, reason: str) -> KillSwitch:
    now = datetime.now(timezone.utc)

    async def work(session):
        row = await session.fetch_one(
            "update kill_switches set engaged = false, reason = %s, released_at = %s "
            "where id = %s returning *",
            (reason, now, switch_id),
        )
        if row is None:
            raise ConfigError("The stop switch is not stored. مفتاح الإيقاف غير مسجّل.")
        return _switch(row)

    return await _db(adapter).transaction(ctx, work)


async def engaged_for(adapter, ctx, *, workspace_id, account_id, action, autonomous: bool):
    del action

    async def work(session):
        row = await session.fetch_one(
            "select * from kill_switches where engaged and ("
            "(scope = 'tenant' and scope_id = %s) or "
            "(scope = 'workspace' and scope_id = %s) or "
            "(scope = 'account' and scope_id = %s) or "
            "(scope = 'autonomous' and %s and scope_id = %s)"
            ") limit 1",
            (ctx.tenant_id, workspace_id, account_id, autonomous, ctx.tenant_id),
        )
        return None if row is None else _switch(row)

    return await _db(adapter).transaction(ctx, work)
