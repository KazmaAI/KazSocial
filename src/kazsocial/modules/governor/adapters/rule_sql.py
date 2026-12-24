"""Governor rows for the Personal path: decisions, circuits and the stop switch."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.ports import (
    REMOVAL_ONLY_ACTIONS,
    BlackoutPeriod,
    BlackoutReason,
    CheckStep,
    Circuit,
    CircuitId,
    CircuitMode,
    ClosedResponse,
    CrisisLevel,
    CrisisMode,
    Decision,
    DecisionId,
    KillScope,
    KillSwitch,
    KillSwitchId,
    Outcome,
    PostingCaps,
    QuietAction,
    QuietHours,
    SubjectLevel,
    SubjectPolicy,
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
        unread=bool(row["unread"]),
        not_before=row["not_before"],
    )


async def record_decision(adapter, ctx, decision: Decision) -> DecisionId:
    reason_en = decision.reason.en if decision.reason else None
    reason_ar = decision.reason.ar if decision.reason else None

    async def work(session):
        await session.execute(
            "insert into governor_decisions (id, tenant_id, action, account_id, outcome, "
            "decided_at, step, reason_en, reason_ar, use, interaction_id, person_id, "
            "approval_request_id, floor_ids, draft_id, draft_version, content_digest, unread, not_before) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                decision.id, ctx.tenant_id, decision.action, decision.account_id,
                decision.outcome.value, decision.decided_at,
                decision.step.value if decision.step else None, reason_en, reason_ar,
                decision.use.value if decision.use else None, decision.interaction_id,
                decision.person_id, decision.approval_request_id, list(decision.floor_ids),
                decision.draft_id, decision.draft_version, decision.content_digest,
                decision.unread, decision.not_before,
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
        stored = await session.fetch_value(
            "insert into governor_circuits (id, tenant_id, account_id, use, mode, trust, "
            "allowed_person_ids, allowed_lists, allowed_tags, members_allowed, closed_response, "
            "per_person_per_day, archived) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, use) do update set "
            "mode = excluded.mode, trust = excluded.trust, "
            "allowed_person_ids = excluded.allowed_person_ids, "
            "allowed_lists = excluded.allowed_lists, allowed_tags = excluded.allowed_tags, "
            "members_allowed = excluded.members_allowed, "
            "closed_response = excluded.closed_response, "
            "per_person_per_day = excluded.per_person_per_day, archived = excluded.archived "
            "returning id",
            (
                circuit.id, ctx.tenant_id, circuit.account_id, circuit.use.value, circuit.mode.value,
                circuit.trust.value, list(circuit.allowed_people), list(circuit.allowed_lists),
                list(circuit.allowed_tags), circuit.members_allowed, circuit.closed_response.value,
                circuit.per_person_per_day, circuit.archived,
            ),
        )
        return CircuitId(stored)

    if circuit.per_person_per_day is not None and circuit.per_person_per_day < 1:
        raise ConfigError(
            "A limit per person is at least 1, or none. "
            "الحد لكل شخص 1 على الأقل، أو لا حد.")
    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:  # the database's own word on a row that is not there
        if "governor_circuits_tenant_id_account_id_fkey" in str(exc):
            raise ConfigError("The account is not stored. الحساب غير مسجّل.") from exc
        raise


def _switch(row: dict) -> KillSwitch:
    return KillSwitch(
        id=KillSwitchId(row["id"]),
        scope=KillScope(str(row["scope"])),
        engaged=bool(row["engaged"]),
        reason=str(row["reason"] or ""),
        engaged_by=row["engaged_by"],
        at=row["engaged_at"] or row["created_at"],
        scope_id=row["scope_id"],
        action=row.get("action") or None,
    )


#: The scopes that cover the whole organisation: their row is the organisation's.
_ORGANISATION_SCOPES = (KillScope.TENANT, KillScope.AUTONOMOUS, KillScope.ACTION_TYPE)
_NO_SCOPE_ROW = (
    "The stop switch needs the row it covers. مفتاح الإيقاف يحتاج إلى نطاقه."
)
_BAD_ACTION = (
    "The stop switch needs one known action, and only an action switch names one. "
    "مفتاح الإيقاف يحتاج إجراء معروفا واحدا، ولا يسمّيه إلا مفتاح الإجراء."
)


def _scope_id(ctx, scope: KillScope, scope_id):
    """The row the switch covers. A switch that could never be found is refused."""
    if scope in _ORGANISATION_SCOPES:
        if scope_id is not None and str(scope_id) != str(ctx.tenant_id):
            raise ConfigError(_NO_SCOPE_ROW)
        return ctx.tenant_id
    if scope_id is None:
        raise ConfigError(_NO_SCOPE_ROW)
    return scope_id


async def engage(adapter, ctx, scope: KillScope, reason: str, *, scope_id=None, action=None):
    covered = _scope_id(ctx, scope, scope_id)
    named = str(action or "")
    if (scope is KillScope.ACTION_TYPE) != bool(named):
        raise ConfigError(_BAD_ACTION)
    now = datetime.now(timezone.utc)
    switch_id = new_id()

    async def work(session):
        row = await session.fetch_one(
            "insert into kill_switches "
            "(id, tenant_id, scope, scope_id, action, engaged, reason, engaged_at) "
            "values (%s, %s, %s, %s, %s, true, %s, %s) "
            "on conflict (tenant_id, scope, scope_id) do update set "
            "engaged = true, reason = excluded.reason, engaged_at = excluded.engaged_at "
            "returning *",
            (switch_id, ctx.tenant_id, scope.value, covered, named, reason, now),
        )
        return _switch(row)

    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:  # the database's own word on what can never be found
        said = str(exc)
        if "kazsocial stop switch" in said:
            raise ConfigError(_BAD_ACTION) from exc
        if "_there" in said and "kill_switches" in said:
            raise ConfigError(_NO_SCOPE_ROW) from exc
        raise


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
    """The engaged switch that covers this action. The organisation is the row's own.

    An action that only removes words is covered by none.
    """
    if str(action) in REMOVAL_ONLY_ACTIONS:
        return None

    async def work(session):
        row = await session.fetch_one(
            "select * from kill_switches where engaged and tenant_id = %s and ("
            "scope = 'tenant' or "
            "(scope = 'workspace' and scope_id = %s) or "
            "(scope = 'account' and scope_id = %s) or "
            "(scope = 'action_type' and action in ('', %s)) or "
            "(scope = 'autonomous' and %s)"
            ") limit 1",
            (ctx.tenant_id, workspace_id, account_id, str(action), autonomous),
        )
        return None if row is None else _switch(row)

    return await _db(adapter).transaction(ctx, work)


def _note(row: dict) -> Bilingual | None:
    en, ar = row["note_en"], row["note_ar"]
    if en or ar:
        return Bilingual(str(en or ""), str(ar or ""))
    return None


def _subject_policy(row: dict) -> SubjectPolicy:
    return SubjectPolicy(
        id=row["id"], subject=str(row["subject"]), terms=tuple(row["terms"] or ()),
        level=SubjectLevel(str(row["level"])), note=_note(row),
        applies_to_incoming=bool(row["applies_to_incoming"]),
        applies_to_outgoing=bool(row["applies_to_outgoing"]),
        archived=bool(row["archived"]),
    )


async def subject_policies(adapter, ctx) -> tuple[SubjectPolicy, ...]:
    """Every subject policy; the caller skips an archived one."""

    async def work(session):
        rows = await session.fetch_all(
            "select id, subject, terms, level, note_en, note_ar, applies_to_incoming, "
            "applies_to_outgoing, archived from subject_policies order by created_at, id",
        )
        return tuple(_subject_policy(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


def _quiet_hours(row: dict) -> QuietHours:
    return QuietHours(
        id=row["id"], weekdays=tuple(int(day) for day in row["weekdays"] or ()),
        start=row["starts_at_local"], end=row["ends_at_local"],
        time_zone=str(row["timezone"]), action=QuietAction(str(row["action"])),
        account_id=row["account_id"], archived=bool(row["archived"]),
        workspace_id=row["workspace_id"],
    )


async def quiet_hours(adapter, ctx) -> tuple[QuietHours, ...]:
    """Every quiet-hours rule; the caller decides by the account and the clock."""

    async def work(session):
        rows = await session.fetch_all(
            "select id, account_id, workspace_id, timezone, weekdays, starts_at_local, "
            "ends_at_local, action, archived from quiet_hours order by created_at, id",
        )
        return tuple(_quiet_hours(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


def _blackout(row: dict) -> BlackoutPeriod:
    return BlackoutPeriod(
        id=row["id"], reason=BlackoutReason(str(row["reason"])),
        start=row["starts_at"], end=row["ends_at"], note=_note(row),
        account_ids=tuple(row["account_ids"] or ()),
        allow_essential=bool(row["allow_essential"]), archived=bool(row["archived"]),
        workspace_id=row["workspace_id"],
    )


async def blackout_periods(adapter, ctx, since: datetime | None) -> tuple[BlackoutPeriod, ...]:
    """The blackout periods that end after *since*, or all of them."""

    async def work(session):
        rows = await session.fetch_all(
            "select id, reason, starts_at, ends_at, note_en, note_ar, account_ids, "
            "allow_essential, archived, workspace_id from blackout_periods "
            "where %s::timestamptz is null or ends_at > %s "
            "order by starts_at, id",
            (since, since),
        )
        return tuple(_blackout(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


async def posting_caps(adapter, ctx, account_id) -> PostingCaps | None:
    """One account's caps, or None when it has no row."""

    async def work(session):
        row = await session.fetch_one(
            "select account_id, posts_per_hour, posts_per_day, replies_per_hour, "
            "replies_per_day, dms_per_day, min_gap_minutes from posting_caps "
            "where account_id = %s",
            (account_id,),
        )
        if row is None:
            return None
        return PostingCaps(
            account_id=row["account_id"], posts_per_hour=row["posts_per_hour"],
            posts_per_day=row["posts_per_day"], replies_per_hour=row["replies_per_hour"],
            replies_per_day=row["replies_per_day"], dms_per_day=row["dms_per_day"],
            min_gap_minutes=int(row["min_gap_minutes"]),
        )

    return await _db(adapter).transaction(ctx, work)


async def crisis_mode(adapter, ctx, workspace_id) -> CrisisMode:
    """One workspace's crisis level; no row is the normal level, none."""

    async def work(session):
        row = await session.fetch_one(
            "select workspace_id, level, since, declared_by, holding_template_id, note "
            "from crisis_modes where workspace_id = %s",
            (workspace_id,),
        )
        if row is None:
            return CrisisMode(workspace_id, CrisisLevel.NONE)
        return CrisisMode(
            workspace_id=row["workspace_id"], level=CrisisLevel(str(row["level"])),
            since=row["since"], declared_by=row["declared_by"],
            holding_template_id=row["holding_template_id"], note=str(row["note"]),
        )

    return await _db(adapter).transaction(ctx, work)
