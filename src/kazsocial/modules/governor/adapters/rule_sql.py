"""Governor rows for the Personal path: decisions, circuits and the stop switch."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from kazsocial.kernel.context import ActorKind
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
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
    EngagementRules,
    Escalation,
    EscalationId,
    EscalationState,
    EscalationTrigger,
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


async def audit(session, ctx, action: str, target_type: str, target_id, details: dict,
                workspace_id=None) -> None:
    """Who changed which rule and when, in the transaction that changes it."""
    await session.execute(
        "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
        (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, workspace_id, action, target_type,
         str(target_id), json.dumps(details, default=str), ctx.trace_id),
    )


def _member(ctx):
    return ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None


async def _write(adapter, ctx, work, names: dict[str, str] | None = None):
    """Run one write. The database's word on a row that is not there is said plainly."""
    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:
        for constraint, said in (names or {}).items():
            if constraint in str(exc):
                raise ConfigError(said) from exc
        raise


_NO_ACCOUNT = "The account is not stored. الحساب غير مسجّل."
_NO_WORKSPACE = "The workspace is not stored. مساحة العمل غير مسجّلة."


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
        await audit(session, ctx, "governor.circuit_saved", "circuit", stored, {
            "account": circuit.account_id, "use": circuit.use.value, "mode": circuit.mode.value,
            "trust": circuit.trust.value, "per_person_per_day": circuit.per_person_per_day,
            "people": len(circuit.allowed_people), "groups": list(circuit.allowed_tags),
            "members": circuit.members_allowed, "archived": circuit.archived,
        })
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
            "select * from kazsocial_stop_covering(%s, %s, %s, %s, %s) limit 1",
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


async def subject_policy_versions(adapter, ctx) -> dict:
    async def work(session):
        return await session.fetch_all(
            "select id, updated_at from subject_policies where tenant_id = %s", (ctx.tenant_id,))

    return {row["id"]: row["updated_at"] for row in await _db(adapter).transaction(ctx, work)}


async def save_subject_policy(adapter, ctx, policy, version) -> object:
    """In the bound workspace. A new one takes no version; a change names the one it read."""
    note = policy.note
    values = (policy.subject, fold(policy.subject), policy.level.value, list(policy.terms),
              None if note is None else note.en, None if note is None else note.ar,
              policy.applies_to_incoming, policy.applies_to_outgoing, policy.archived)

    async def work(session):
        held = await session.fetch_one(
            "select updated_at from subject_policies where tenant_id = %s and id = %s for update",
            (ctx.tenant_id, policy.id))
        if (held["updated_at"] if held else None) != version:
            raise RefusedBeforeEffect(
                "It changed since you read it. تغيّر بعد أن قرأته.", reason="version")
        if held is None:
            await session.execute(
                "insert into subject_policies (subject, subject_folded, level, terms, note_en, "
                "note_ar, applies_to_incoming, applies_to_outgoing, archived, id, tenant_id, "
                "workspace_id, declared_by) values (%s, %s, %s, %s::text[], %s, %s, %s, %s, %s, "
                "%s, %s, %s, %s)",
                (*values, policy.id, ctx.tenant_id, ctx.workspace_id,
                 ctx.actor.id if ctx.actor.kind.value == "member" else None))
        else:
            await session.execute(
                "update subject_policies set subject = %s, subject_folded = %s, level = %s, "
                "terms = %s::text[], note_en = %s, note_ar = %s, applies_to_incoming = %s, "
                "applies_to_outgoing = %s, archived = %s where tenant_id = %s and id = %s",
                (*values, ctx.tenant_id, policy.id))
        await session.execute(
            "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, '{}'::jsonb, %s)",
            (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, ctx.workspace_id,
             "governor.subject_policy.saved", "subject_policy", str(policy.id), ctx.trace_id))

    await _db(adapter).transaction(ctx, work)
    return policy.id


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


async def save_quiet_hours(adapter, ctx, quiet: QuietHours):
    """A rule with no time zone takes the organisation's."""

    async def work(session):
        await session.execute(
            "insert into quiet_hours (id, tenant_id, workspace_id, account_id, timezone, weekdays, "
            "starts_at_local, ends_at_local, action, archived) values (%s, %s, %s, %s, "
            "coalesce(nullif(%s, ''), (select timezone from tenants where id = %s)), "
            "%s, %s, %s, %s, %s) on conflict (id) do update set workspace_id = excluded.workspace_id, "
            "account_id = excluded.account_id, timezone = excluded.timezone, "
            "weekdays = excluded.weekdays, starts_at_local = excluded.starts_at_local, "
            "ends_at_local = excluded.ends_at_local, action = excluded.action, "
            "archived = excluded.archived",
            (quiet.id, ctx.tenant_id, quiet.workspace_id, quiet.account_id, quiet.time_zone,
             ctx.tenant_id, list(quiet.weekdays), quiet.start, quiet.end, quiet.action.value,
             quiet.archived),
        )
        await audit(session, ctx, "governor.quiet_hours_saved", "quiet_hours", quiet.id, {
            "start": quiet.start, "end": quiet.end, "weekdays": list(quiet.weekdays),
            "time_zone": quiet.time_zone, "action": quiet.action.value, "account": quiet.account_id,
            "archived": quiet.archived,
        }, quiet.workspace_id)
        return quiet.id

    return await _write(adapter, ctx, work, {
        "quiet_hours_tenant_id_workspace_id_fkey": _NO_WORKSPACE,
        "quiet_hours_tenant_id_account_id_fkey": _NO_ACCOUNT})


async def save_blackout_period(adapter, ctx, period: BlackoutPeriod):
    note = period.note
    name = note.en if note else period.reason.value

    async def work(session):
        await session.execute(
            "insert into blackout_periods (id, tenant_id, workspace_id, name, reason, note_en, note_ar, "
            "account_ids, starts_at, ends_at, allow_essential, archived, created_by) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (id) do update set workspace_id = excluded.workspace_id, name = excluded.name, "
            "reason = excluded.reason, note_en = excluded.note_en, note_ar = excluded.note_ar, "
            "account_ids = excluded.account_ids, starts_at = excluded.starts_at, "
            "ends_at = excluded.ends_at, allow_essential = excluded.allow_essential, "
            "archived = excluded.archived",
            (period.id, ctx.tenant_id, period.workspace_id, name, period.reason.value,
             None if note is None else note.en, None if note is None else note.ar,
             list(period.account_ids), period.start, period.end, period.allow_essential,
             period.archived, _member(ctx)),
        )
        await audit(session, ctx, "governor.blackout_saved", "blackout_period", period.id, {
            "start": period.start, "end": period.end, "reason": period.reason.value,
            "accounts": list(period.account_ids), "archived": period.archived,
        }, period.workspace_id)
        return period.id

    return await _write(adapter, ctx, work, {
        "blackout_periods_tenant_id_workspace_id_fkey": _NO_WORKSPACE})


_CAPS = ("posts_per_hour", "posts_per_day", "replies_per_hour", "replies_per_day", "dms_per_day",
         "min_gap_minutes")


async def save_posting_caps(adapter, ctx, caps: PostingCaps) -> None:
    async def work(session):
        await session.execute(
            "insert into posting_caps (id, tenant_id, account_id, posts_per_hour, posts_per_day, "
            "replies_per_hour, replies_per_day, dms_per_day, min_gap_minutes) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id) do update set "
            "posts_per_hour = excluded.posts_per_hour, posts_per_day = excluded.posts_per_day, "
            "replies_per_hour = excluded.replies_per_hour, replies_per_day = excluded.replies_per_day, "
            "dms_per_day = excluded.dms_per_day, min_gap_minutes = excluded.min_gap_minutes",
            (new_id(), ctx.tenant_id, caps.account_id, *(getattr(caps, name) for name in _CAPS)),
        )
        await audit(session, ctx, "governor.posting_caps_saved", "account", caps.account_id,
                    {name: getattr(caps, name) for name in _CAPS})

    await _write(adapter, ctx, work, {"posting_caps_tenant_id_account_id_fkey": _NO_ACCOUNT})


_RULES = ("verified_only", "min_followers", "min_account_age_days", "ignore_suspected_bots",
          "max_replies_per_person_per_day", "answer_replies_to_replies")


async def engagement_rules(adapter, ctx, account_id) -> EngagementRules | None:
    async def work(session):
        row = await session.fetch_one(
            "select account_id, verified_only, min_followers, min_account_age_days, "
            "ignore_suspected_bots, languages, max_replies_per_person_per_day, "
            "answer_replies_to_replies from engagement_rules where account_id = %s",
            (account_id,),
        )
        if row is None:
            return None
        return EngagementRules(
            account_id=row["account_id"], languages=tuple(row["languages"] or ()),
            **{name: row[name] for name in _RULES},
        )

    return await _db(adapter).transaction(ctx, work)


async def save_engagement_rules(adapter, ctx, rules: EngagementRules) -> None:
    async def work(session):
        await session.execute(
            "insert into engagement_rules (id, tenant_id, account_id, verified_only, min_followers, "
            "min_account_age_days, ignore_suspected_bots, max_replies_per_person_per_day, "
            "answer_replies_to_replies, languages) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id) do update set verified_only = excluded.verified_only, "
            "min_followers = excluded.min_followers, "
            "min_account_age_days = excluded.min_account_age_days, "
            "ignore_suspected_bots = excluded.ignore_suspected_bots, "
            "max_replies_per_person_per_day = excluded.max_replies_per_person_per_day, "
            "answer_replies_to_replies = excluded.answer_replies_to_replies, "
            "languages = excluded.languages",
            (new_id(), ctx.tenant_id, rules.account_id,
             *(getattr(rules, name) for name in _RULES), list(rules.languages)),
        )
        await audit(session, ctx, "governor.engagement_rules_saved", "account", rules.account_id,
                    {name: getattr(rules, name) for name in _RULES})

    await _write(adapter, ctx, work, {"engagement_rules_tenant_id_account_id_fkey": _NO_ACCOUNT})


async def set_crisis_mode(adapter, ctx, mode: CrisisMode) -> None:
    """The level, who and when. The event tells staff, in the same transaction."""

    async def work(session):
        await session.execute(
            "insert into crisis_modes (id, tenant_id, workspace_id, level, since, declared_by, "
            "holding_template_id, note) values (%s, %s, %s, %s, now(), %s, %s, %s) "
            "on conflict (tenant_id, workspace_id) do update set level = excluded.level, "
            "since = excluded.since, declared_by = excluded.declared_by, "
            "holding_template_id = excluded.holding_template_id, note = excluded.note",
            (new_id(), ctx.tenant_id, mode.workspace_id, mode.level.value, mode.declared_by,
             mode.holding_template_id, mode.note),
        )
        await session.execute(
            "select kazsocial_append_event(%s, %s, %s, %s, %s, %s::jsonb)",
            (ctx.tenant_id, new_id(), "governor.crisis_changed", "workspace", str(mode.workspace_id),
             json.dumps({"workspace_id": str(mode.workspace_id), "level": mode.level.value})),
        )
        await audit(session, ctx, "governor.crisis_changed", "workspace", mode.workspace_id,
                    {"level": mode.level.value, "note": mode.note}, mode.workspace_id)

    await _write(adapter, ctx, work, {"crisis_modes_tenant_id_workspace_id_fkey": _NO_WORKSPACE})


def _escalation(row: dict) -> Escalation:
    return Escalation(
        id=EscalationId(row["id"]), trigger=EscalationTrigger(str(row["trigger"])),
        state=EscalationState(str(row["state"])), raised_at=row["raised_at"],
        reason=str(row["reason"]), account_id=row["account_id"], person_id=row["person_id"],
        interaction_id=row["interaction_id"], rule_id=row["rule_id"],
        assignee=row["assignee_member_id"], resolved_at=row["resolved_at"],
    )


async def escalations(adapter, ctx, state) -> tuple[Escalation, ...]:
    """Those in *state*; with none named, those nobody has finished."""
    wanted = ["open", "acknowledged"] if state is None else [state.value]

    async def work(session):
        rows = await session.fetch_all(
            "select id, trigger, state, raised_at, reason, account_id, person_id, interaction_id, "
            "rule_id, assignee_member_id, resolved_at from escalations where state = any(%s) "
            "order by raised_at, id",
            (wanted,),
        )
        return tuple(_escalation(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


async def raise_escalation(adapter, ctx, escalation: Escalation):
    async def work(session):
        await session.execute(
            "insert into escalations (id, tenant_id, workspace_id, account_id, rule_id, trigger, "
            "state, reason, person_id, interaction_id) values (%s, %s, "
            "(select workspace_id from conv_accounts where id = %s), %s, %s, %s, 'open', %s, %s, %s)",
            (escalation.id, ctx.tenant_id, escalation.account_id, escalation.account_id,
             escalation.rule_id, escalation.trigger.value, escalation.reason, escalation.person_id,
             escalation.interaction_id),
        )
        await session.execute(
            "select kazsocial_append_event(%s, %s, %s, %s, %s, %s::jsonb)",
            (ctx.tenant_id, new_id(), "governor.escalation_raised", "escalation", str(escalation.id),
             json.dumps({"escalation_id": str(escalation.id), "trigger": escalation.trigger.value})),
        )
        await audit(session, ctx, "governor.escalation_raised", "escalation", escalation.id,
                    {"trigger": escalation.trigger.value})
        return escalation.id

    return await _write(adapter, ctx, work, {
        "escalations_pkey": "This escalation is already stored. هذا التصعيد محفوظ بالفعل.",
        "escalations_tenant_id_": "A row the escalation names is not stored. سطر يسمّيه التصعيد غير مسجّل."})


async def update_escalation(adapter, ctx, escalation_id, state, assignee, note: str = "") -> None:
    """Acknowledge an open one, or finish an unfinished one. Anything else is refused."""
    resolving = state in (EscalationState.RESOLVED, EscalationState.DISMISSED)
    before = ["open", "acknowledged"] if resolving else ["open"]

    async def work(session):
        found = await session.fetch_value(
            "update escalations set state = %s, "
            "assignee_member_id = coalesce(%s, assignee_member_id), "
            "acknowledged_at = coalesce(acknowledged_at, now()), "
            "resolved_at = case when %s then now() end, "
            "resolved_by = case when %s then %s::uuid end, "
            "resolution = case when %s then %s::text end "
            "where id = %s and state = any(%s) returning id",
            (state.value, assignee, resolving, resolving, _member(ctx), resolving, note,
             escalation_id, before),
        )
        if found is None:
            raise ConfigError(
                "The escalation is not stored or is already past this. "
                "التصعيد غير مسجّل أو تجاوز هذه المرحلة.")
        await audit(session, ctx, f"governor.escalation_{state.value}", "escalation", escalation_id,
                    {"assignee": assignee})

    await _write(adapter, ctx, work, {
        "escalations_tenant_id_assignee_member_id_fkey":
            "The member is not stored. العضو غير مسجّل."})


async def allowed_since(adapter, ctx, account_id, since) -> tuple[tuple, ...]:
    async def work(session):
        rows = await session.fetch_all(
            "select decided_at, action, interaction_id, draft_id, id from governor_decisions "
            "where account_id = %s and outcome = 'allow' and decided_at > %s order by decided_at, id",
            (account_id, since),
        )
        return tuple(
            (row["decided_at"], str(row["action"]), row["interaction_id"], row["draft_id"], row["id"])
            for row in rows)

    return await _db(adapter).transaction(ctx, work)
