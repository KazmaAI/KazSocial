"""Flow rows for the Personal path."""

from __future__ import annotations

import json
from uuid import UUID
from kazsocial.kernel.context import ActorKind
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.effects.ports import EffectId, EffectRecord, EffectStatus
from kazsocial.modules.flows.ports import (
    AskKind,
    Flow,
    FlowAnswer,
    FlowApproval,
    FlowId,
    FlowRun,
    FlowRunId,
    FlowRunStatus,
    FlowStatus,
    LimitScope,
)


def _db(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _flow(row: dict) -> Flow:
    return Flow(
        id=FlowId(row["id"]),
        name=str(row["name"]),
        status=FlowStatus(str(row["status"])),
        trigger_id=str(row["trigger_id"]),
        action_id=str(row["action_id"]),
        approval=FlowApproval(str(row["approval"])),
        network_id=str(row["network_id"] or ""),
        interaction_kind=str(row["interaction_kind"] or ""),
        circuit_scope=LimitScope(str(row["circuit_scope"])),
        circuit_id=row["circuit_id"],
        person_scope=LimitScope(str(row["person_scope"])),
        person_id=row["person_id"],
        group_ref=str(row["group_ref"] or ""),
        subject=str(row["subject"] or ""),
        language=str(row["language"] or ""),
        active_from=row["active_from"],
        active_until=row["active_until"],
        active_timezone=str(row["active_timezone"] or "UTC"),
        approval_policy_id=row["approval_policy_id"],
        stopped=str(row["stopped"] or ""),
        workspace_scope=LimitScope(str(row["workspace_scope"])),
        workspace_id=row["workspace_id"],
    )


def _run(row: dict) -> FlowRun:
    return FlowRun(
        id=FlowRunId(row["id"]),
        flow_id=FlowId(row["flow_id"]) if row["flow_id"] else None,
        action_id=str(row["action_id"]),
        status=FlowRunStatus(str(row["status"])),
        ask_kind=AskKind(str(row["ask_kind"])),
        interaction_id=row["interaction_id"],
        account_id=row["account_id"],
        person_id=row["person_id"],
        draft_id=row["draft_id"],
        decision_id=row["decision_id"],
        answer_id=row["answer_id"],
    )


_COLUMNS = (
    "workspace_id", "workspace_scope", "name", "status", "trigger_id", "action_id", "approval",
    "network_id", "interaction_kind", "circuit_scope", "circuit_id", "person_scope", "person_id",
    "group_ref", "subject", "language", "active_from", "active_until", "active_timezone",
    "approval_policy_id", "stopped",
)


def _values(flow: Flow) -> tuple:
    return tuple(getattr(item, "value", item) for item in (getattr(flow, name) for name in _COLUMNS))


async def _audit(session, ctx, action: str, flow_id, details: dict) -> None:
    await session.execute(
        "select kazsocial_audit_append(%s, %s, %s, %s, %s, 'flow', %s, %s::jsonb, %s)",
        (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, ctx.workspace_id, action, str(flow_id),
         json.dumps(details, default=str), ctx.trace_id),
    )


def _told(flow: Flow) -> dict:
    return {"status": flow.status.value, "action": flow.action_id, "approval": flow.approval.value,
            "trigger": flow.trigger_id, "policy": flow.approval_policy_id}


_FLOW_ROWS = (
    ("approval_policy_id",
     "The approval policy is not stored. سياسة الاعتماد غير مسجّلة."),
    ("person_id", "The person is not stored. الشخص غير مسجّل."),
    ("circuit_id", "The circuit is not stored. الدائرة غير مسجّلة."),
    ("workspace_id", "The workspace is not stored. مساحة العمل غير مسجّلة."),
    ("created_by", "The member is not stored. العضو غير مسجّل."),
)


async def _write_flow(adapter, ctx, work):
    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:  # the database's own word on a row that is not there
        said = str(exc)
        if "flows_pkey" in said:
            raise ConfigError(
                "This flow is already stored. هذا التدفق محفوظ بالفعل.") from exc
        for column, message in _FLOW_ROWS:
            if f"flows_tenant_id_{column}_fkey" in said:
                raise ConfigError(message) from exc
        raise


async def create_flow(adapter, ctx, flow: Flow) -> FlowId:
    member = ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None

    async def work(session):
        await session.execute(
            "insert into flows (id, tenant_id, created_by, " + ", ".join(_COLUMNS) + ") "
            "values (%s, %s, %s, " + ", ".join(["%s"] * len(_COLUMNS)) + ")",
            (flow.id, ctx.tenant_id, member, *_values(flow)),
        )
        await _audit(session, ctx, "flows.created", flow.id, _told(flow))
        return flow.id

    return await _write_flow(adapter, ctx, work)


async def update_flow(adapter, ctx, flow: Flow) -> None:
    async def work(session):
        found = await session.fetch_value(
            "update flows set " + ", ".join(f"{name} = %s" for name in _COLUMNS)
            + " where id = %s returning id",
            (*_values(flow), flow.id),
        )
        if found is None:
            raise ConfigError(_NO_FLOW)
        await _audit(session, ctx, "flows.updated", flow.id, _told(flow))

    await _write_flow(adapter, ctx, work)


async def set_status(adapter, ctx, flow_id, status: FlowStatus) -> None:
    """An archived flow stays archived."""

    async def work(session):
        found = await session.fetch_value(
            "update flows set status = %s where id = %s and (status <> 'archived' or %s) returning id",
            (status.value, flow_id, status is FlowStatus.ARCHIVED),
        )
        if found is None:
            raise ConfigError(_NO_FLOW)
        await _audit(session, ctx, f"flows.{status.value}", flow_id, {"status": status.value})

    await _write_flow(adapter, ctx, work)


_NO_FLOW = "The flow is not stored or is archived. التدفق غير مسجّل أو مؤرشف."


async def get_flow(adapter, ctx, flow_id):
    async def work(session):
        row = await session.fetch_one("select * from flows where id = %s", (flow_id,))
        return None if row is None else _flow(row)

    return await _db(adapter).transaction(ctx, work)


async def list_flows(adapter, ctx, *, status: FlowStatus | None = None) -> list[Flow]:
    async def work(session):
        if status is None:
            rows = await session.fetch_all("select * from flows order by created_at")
        else:
            rows = await session.fetch_all(
                "select * from flows where status = %s order by created_at", (status.value,),
            )
        return [_flow(row) for row in rows]

    return await _db(adapter).transaction(ctx, work)


async def start_run(adapter, ctx, run: FlowRun, *, reason=None) -> FlowRunId:
    """*reason*, English and Arabic, is told to staff with a refused run."""

    async def work(session):
        await _insert_run(session, ctx, run)
        if reason is not None:
            await tell_staff(session, ctx, "flows.run_refused", reason, run_id=run.id)
        return run.id

    return await _db(adapter).transaction(ctx, work)


#: Why a direct send is refused while an approval is still being waited for.
WAITING_HOLDS = (
    "A reply to this interaction is waiting for approval. Decide that one first. "
    "يوجد رد على هذا التفاعل ينتظر الاعتماد. احسم ذلك الرد أولا."
)


#: Why a second answer to one platform message is refused.
ANSWERED_BEFORE = (
    "This message was already answered on an earlier connection of the account. "
    "سبق الرد على هذه الرسالة في ربط سابق للحساب."
)


def _answered_before(exc: Exception) -> PolicyRefused | None:
    """The refusal for the database's one answer to a message (flows 0018)."""
    constraint = getattr(getattr(exc, "diag", None), "constraint_name", None)
    if constraint != "flow_answers_message_idx":
        return None
    return PolicyRefused(ANSWERED_BEFORE, policy_id="flows.answered")


async def claim_delivery(
    session, ctx, answer_id, account_id, post_key, effect_id, intent, *, waiting_run_id=None,
):
    """Claim the answer slot and the journal row in the caller's transaction.

    Returns whether this call won, and the journal id already on the slot when
    it did not. The slot read stays in this module. The journal insert is the
    function ``kazsocial_claim_delivery``.
    """
    try:
        won = await session.fetch_value(
            "select kazsocial_claim_delivery(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                ctx.tenant_id, answer_id, account_id, post_key, effect_id,
                intent.workspace_id or ctx.workspace_id, intent.kind, intent.target,
                intent.idempotency_key, intent.request_digest, intent.summary,
                ctx.actor.kind.value, ctx.actor.id,
            ),
        )
    except Exception as exc:
        refused = _answered_before(exc)
        if refused is None:
            raise
        raise refused from None
    if won is True:
        # Read after the slot is held: a waiting run stored meanwhile is seen.
        # Raising rolls the claim and the journal row back together.
        holder = await session.fetch_value(
            "select id from flow_runs where (interaction_id = %s "
            "or (interaction_id is null and draft_id = %s)) "
            "and status = 'waiting_for_approval' limit 1",
            (intent.interaction_id, intent.draft_id),
        )
        if holder is not None and str(holder) != str(waiting_run_id):
            raise PolicyRefused(WAITING_HOLDS, policy_id="flows.waiting")
        return True, effect_id
    existing = await session.fetch_value(
        "select effect_id from flow_answers "
        "where tenant_id = %s and account_id = %s and post_key = %s",
        (ctx.tenant_id, account_id, post_key),
    )
    if existing is None:
        # Refused because another attempt may still land: its stored outcome is
        # this send's answer.
        existing = await session.fetch_value(
            "select kazsocial_effect_may_land(%s, %s, split_part(%s, ':', 2), %s)",
            (ctx.tenant_id, account_id, intent.idempotency_key, intent.idempotency_key),
        )
    return False, existing


async def send_time(adapter, ctx, run_id) -> tuple:
    """The time the run must not send before, and when it was first found due."""

    async def work(session):
        row = await session.fetch_one(
            "select send_at, send_reached_at from flow_runs where tenant_id = %s and id = %s",
            (ctx.tenant_id, run_id),
        )
        return (None, None) if row is None else (row["send_at"], row["send_reached_at"])

    return await _db(adapter).transaction(ctx, work)


async def mark_due(adapter, ctx, run_id) -> None:
    async def work(session):
        await session.execute(
            "update flow_runs set send_reached_at = now() "
            "where tenant_id = %s and id = %s and send_reached_at is null",
            (ctx.tenant_id, run_id),
        )

    await _db(adapter).transaction(ctx, work)


async def change_send_time(adapter, ctx, run_id, at) -> bool:
    """A new time, only for a waiting run whose own time has not begun."""

    async def work(session):
        return await session.execute(
            "update flow_runs set send_at = %s where tenant_id = %s and id = %s "
            "and status = 'waiting_for_approval' and send_reached_at is null "
            "and send_at > now()",
            (at, ctx.tenant_id, run_id),
        ) == 1

    return await _db(adapter).transaction(ctx, work)


async def waiting_of_draft(adapter, ctx, draft_id):
    async def work(session):
        return await session.fetch_value(
            "select id from flow_runs where tenant_id = %s and draft_id = %s "
            "and status = 'waiting_for_approval' order by created_at limit 1",
            (ctx.tenant_id, draft_id),
        )

    return await _db(adapter).transaction(ctx, work)


async def start_reply(
    adapter, ctx, run: FlowRun, answer: FlowAnswer, policy_id=None, asked_by=None,
    send_at=None,
) -> FlowRunId:
    """The answer slot and the run in one transaction, with the flow's policy.

    The policy is stored with the run, not named later: a crash between the two
    would leave a valid waiting run that looks stale.
    """

    async def work(session):
        await session.execute(
            "insert into flow_answers (id, tenant_id, account_id, post_key) values (%s, %s, %s, %s)",
            (answer.id, ctx.tenant_id, answer.account_id, answer.post_key),
        )
        await _insert_run(session, ctx, run, policy_id=policy_id, asked_by=asked_by, send_at=send_at)
        # A hold ends where a person's approval begins: a later one starts anew.
        await session.execute(
            "delete from flow_holds where tenant_id = %s and interaction_id = %s",
            (ctx.tenant_id, run.interaction_id or run.draft_id),
        )
        return run.id

    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:
        refused = _answered_before(exc)
        if refused is None:
            raise
        raise refused from None


async def _insert_run(
    session, ctx, run: FlowRun, policy_id=None, asked_by=None, send_at=None,
) -> None:
    await session.execute(
        "insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind, "
        "interaction_id, answer_id, account_id, person_id, draft_id, decision_id, "
        "approval_policy_id, asked_by, send_at) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            run.id, ctx.tenant_id, run.flow_id, run.action_id, run.status.value, run.ask_kind.value,
            run.interaction_id, run.answer_id, run.account_id, run.person_id, run.draft_id,
            run.decision_id, policy_id, asked_by, send_at,
        ),
    )


async def waiting_state(adapter, ctx, run_id):
    """The request a waiting run names, its policy, and whether its cards were sent."""

    async def work(session):
        return await session.fetch_one(
            "select approval_request_id, approval_policy_id, cards_sent_at, "
            "card_attempts, card_next_attempt_at, asked_by from flow_runs where id = %s",
            (run_id,),
        )

    return await _db(adapter).transaction(ctx, work)


async def set_waiting_request(adapter, ctx, run_id, request_id, policy_id) -> None:
    """Store the exact request a waiting run waits for, and the policy it is under."""

    async def work(session):
        # A person is asked anew: the time they take is not quiet hours', and a
        # later hold starts a new bound.
        await session.execute(
            "delete from flow_holds where tenant_id = %s and interaction_id in ("
            "select coalesce(interaction_id, draft_id) from flow_runs where id = %s "
            "and status = 'waiting_for_approval' "
            "and approval_request_id is distinct from %s)",
            (ctx.tenant_id, run_id, request_id),
        )
        await session.execute(
            "update flow_runs set approval_request_id = %s, approval_policy_id = %s "
            "where id = %s and status = 'waiting_for_approval'",
            (request_id, policy_id, run_id),
        )

    await _db(adapter).transaction(ctx, work)


async def cards_unsent(adapter, ctx, run_id) -> None:
    """This waiting run's cards are to be sent again, for a new request."""

    async def work(session):
        await session.execute(
            "update flow_runs set cards_sent_at = null, card_next_attempt_at = null "
            "where id = %s and status = 'waiting_for_approval'",
            (run_id,),
        )

    await _db(adapter).transaction(ctx, work)


async def mark_cards_sent(adapter, ctx, run_id, *, note: str = "") -> None:
    """The cards are all settled. A later retry does not send one again.

    *note* is kept in ``card_last_error`` for an administrator: a card the chat
    app refused leaves it, a clean pass clears it.
    """

    async def work(session):
        await session.execute(
            "update flow_runs set cards_sent_at = now(), card_next_attempt_at = null, "
            "card_last_error = %s where id = %s and status = 'waiting_for_approval'",
            (note, run_id),
        )

    await _db(adapter).transaction(ctx, work)


async def clear_cards_mark(adapter, ctx) -> None:
    """A new reviewer linked: every waiting run asks its eligible reviewers again.

    The card journal key is the request and the link, so a card already sent is
    not sent twice; only a reviewer who was not asked yet receives one.
    """

    async def work(session):
        await session.execute(
            "update flow_runs set cards_sent_at = null, card_next_attempt_at = null "
            "where status = 'waiting_for_approval' and cards_sent_at is not null",
        )

    await _db(adapter).transaction(ctx, work)


async def waiting_runs_without_cards(
    adapter, ctx, *, now=None, limit: int = 50,
) -> list[FlowRun]:
    """Waiting runs whose cards were not all sent and whose next attempt is due.

    Every account's oldest comes before any account's second, so one account
    whose cards cannot go does not fill the limit.
    """

    async def work(session):
        rows = await session.fetch_all(
            "select * from flow_runs where id in ("
            "select id from ("
            "select id, created_at, row_number() over "
            "(partition by account_id order by created_at, id) as turn "
            "from flow_runs where status = 'waiting_for_approval' "
            "and cards_sent_at is null "
            "and (card_next_attempt_at is null or card_next_attempt_at <= coalesce(%s, now()))"
            ") due order by turn, created_at, id limit %s"
            ") order by created_at, id",
            (now, limit),
        )
        return [_run(row) for row in rows]

    return await _db(adapter).transaction(ctx, work)


#: A hold is over once a reply run of its interaction has ended since it began:
#: what is sent after that is another reply.
_HOLD_OVER = (
    "exists (select 1 from flow_runs run where run.tenant_id = held.tenant_id "
    "and coalesce(run.interaction_id, run.draft_id) = held.interaction_id "
    "and run.action_id <> 'flows.draft' "
    "and run.status in ('done', 'refused', 'failed', 'unknown') "
    "and run.updated_at >= held.held_since)"
)


async def held_since(adapter, ctx, interaction_id, until=None) -> datetime | None:
    """When this reply was first held. See :meth:`FlowStorePort.held_since`."""

    async def work(session):
        if until is None:
            return await session.fetch_value(
                "select held.held_since from flow_holds held where held.tenant_id = %s "
                "and held.interaction_id = %s and not " + _HOLD_OVER,
                (ctx.tenant_id, interaction_id),
            )
        return await session.fetch_value(
            "insert into flow_holds as held (tenant_id, interaction_id, held_until) "
            "values (%s, %s, %s) on conflict (tenant_id, interaction_id) do update set "
            "held_since = case when " + _HOLD_OVER + " then now() else held.held_since end, "
            "held_until = excluded.held_until returning held_since",
            (ctx.tenant_id, interaction_id, until),
        )

    return await _db(adapter).transaction(ctx, work)


async def next_card_attempt_at(adapter, ctx) -> datetime | None:
    """When the earliest unsent card is due, or None. A run with no stored time is due now."""

    async def work(session):
        return await session.fetch_value(
            "select min(coalesce(card_next_attempt_at, clock_timestamp())) "
            "from flow_runs where tenant_id = %s and status = 'waiting_for_approval' "
            "and cards_sent_at is null",
            (ctx.tenant_id,),
        )

    return await _db(adapter).transaction(ctx, work)


async def record_card_fault(
    adapter, ctx, run_id, *, attempts: int, next_attempt_at, error: str,
) -> None:
    """Store a card fault on the run: the attempts and when to try again."""

    async def work(session):
        await session.execute(
            "update flow_runs set card_attempts = %s, card_next_attempt_at = %s, "
            "card_last_error = %s where id = %s and status = 'waiting_for_approval'",
            (attempts, next_attempt_at, error, run_id),
        )

    await _db(adapter).transaction(ctx, work)


_SETTLED = frozenset({"done", "refused", "failed", "unknown"})


async def finish_waiting(
    adapter, ctx, run_id, decision_id, status: FlowRunStatus, *, reason=None,
) -> None:
    """Record the delivery outcome. A waiting run is the only row that changes.

    *reason*, English and Arabic, is told to staff in the same transaction.
    """
    if status.value not in _SETTLED:
        raise ConfigError(
            "A waiting run settles to done, refused, failed or unknown. "
            "تشغيل الانتظار يستقر على تم أو رفض أو فشل أو غير معروف.",
        )

    async def work(session):
        updated = await session.fetch_value(
            "update flow_runs set status = %s, decision_id = %s "
            "where id = %s and status = 'waiting_for_approval' returning id",
            (status.value, decision_id, run_id),
        )
        if updated is None:
            raise ConfigError("The waiting run was not settled. لم يُغلق تشغيل الانتظار.")
        if reason is not None:
            await tell_staff(session, ctx, "flows.run_refused", reason, run_id=run_id)

    await _db(adapter).transaction(ctx, work)


async def release_answer(
    adapter, ctx, account_id, post_key: str, effect_id=None, waiting_run_id=None,
) -> None:
    """Drop the slot when every run on it is refused or failed. The run stays.

    A done, unknown, or still-waiting run keeps the slot. The caller must
    prove it owns the slot: the journal row it claimed (*effect_id*) or the
    waiting run that claimed it (*waiting_run_id*). No owner releases nothing.
    The named journal row must be settled; a running, done or unknown send
    keeps the slot. The link is cleared before the delete, so the refused run
    is not removed with the slot.
    """
    if effect_id is None and waiting_run_id is None:
        raise ConfigError(
            "A release names the effect or the waiting run it owns. "
            "التحرير يسمي الإجراء أو التشغيل المنتظر الذي يملكه.",
        )

    async def work(session):
        row = await session.fetch_one(
            "select id, effect_id from flow_answers "
            "where tenant_id = %s and account_id = %s and post_key = %s for update",
            (ctx.tenant_id, account_id, post_key),
        )
        if row is None:
            return
        held = row["effect_id"]
        if effect_id is not None and str(held) != str(effect_id):
            return
        if waiting_run_id is not None:
            mine = await session.fetch_value(
                "select count(*) from flow_runs where id = %s and answer_id = %s",
                (waiting_run_id, row["id"]),
            )
            if int(mine or 0) == 0:
                return
        if held is not None and not await session.fetch_value(
            "select kazsocial_effect_settled(%s)", (held,),
        ):
            return
        run = await session.fetch_value(
            "select count(*) from flow_runs where answer_id = %s "
            "and status not in ('refused', 'failed')",
            (row["id"],),
        )
        if int(run or 0) > 0:
            return
        await session.execute(
            "update flow_runs set answer_id = null where answer_id = %s", (row["id"],),
        )
        await session.execute("delete from flow_answers where id = %s", (row["id"],))

    await _db(adapter).transaction(ctx, work)


async def get_run(adapter, ctx, run_id):
    async def work(session):
        row = await session.fetch_one("select * from flow_runs where id = %s", (run_id,))
        return None if row is None else _run(row)

    return await _db(adapter).transaction(ctx, work)


async def runs_for_interaction(adapter, ctx, interaction_id) -> list[FlowRun]:
    async def work(session):
        rows = await session.fetch_all(
            "select * from flow_runs where interaction_id = %s "
            "or (interaction_id is null and draft_id = %s) order by created_at",
            (interaction_id, interaction_id),
        )
        return [_run(row) for row in rows]

    return await _db(adapter).transaction(ctx, work)


async def answer_held(adapter, ctx, interaction_id) -> bool:
    """True when a reply run already holds the slot for this interaction."""

    async def work(session):
        found = await session.fetch_value(
            "select count(*) from flow_runs where interaction_id = %s "
            "and action_id in ('flows.answer', 'flows.send_private') "
            "and status in ('queued', 'running', 'waiting_for_approval', 'done', 'unknown')",
            (interaction_id,),
        )
        return int(found or 0) > 0

    return await _db(adapter).transaction(ctx, work)


def _reconciled_status(result: EffectResult) -> str:
    if result.outcome is Outcome.DONE:
        return "reconciled_done"
    if result.outcome is Outcome.REFUSED:
        return "reconciled_absent"
    return "unknown"


def _effect(row: dict) -> EffectRecord:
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


#: What staff read about a send that did not end as sent, in both languages.
NOT_DELIVERED = (
    "The message was not delivered. The approval is not used again.",
    "لم تُسلَّم الرسالة. لا يُستعمل الاعتماد مرة أخرى.",
)
WITHDRAWN = (
    "The approval no longer permits this send. Nothing was sent.",
    "لم يعد الاعتماد يصرّح بهذا الإرسال. لم يُرسل شيء.",
)
PERSON_MUST_LOOK = (
    "It is unknown whether the message was sent. A person must look.",
    "لا يُعرف هل أُرسلت الرسالة. يجب أن يراجعها شخص.",
)


async def tell_staff(session, ctx, event_type: str, reason, *, run_id=None, effect_id=None) -> None:
    """One outbox event for staff, in the caller's transaction. No message text.

    A run a member asked for names them, so that they are told too.
    """
    subject = run_id if run_id is not None else effect_id
    payload = {
        "reason_en": reason[0], "reason_ar": reason[1],
        "run_id": None if run_id is None else str(run_id),
        "effect_id": None if effect_id is None else str(effect_id),
    }
    await session.execute(
        "select kazsocial_append_event(%s, %s, %s, %s, %s, %s::jsonb || coalesce(("
        "select jsonb_build_object('writer_id', asked_by) from flow_runs "
        "where id = %s and asked_by is not null), '{}'::jsonb))",
        (
            ctx.tenant_id, new_id(), event_type,
            "flow_run" if run_id is not None else "effect", str(subject),
            json.dumps(payload, ensure_ascii=False), run_id,
        ),
    )


async def tell_run_gone(adapter, ctx, reason, run_id, effect_id) -> None:
    """Tell staff why a send ended whose run is no longer stored."""

    async def work(session):
        await tell_staff(
            session, ctx, "flows.run_refused", reason, run_id=run_id, effect_id=effect_id,
        )

    await _db(adapter).transaction(ctx, work)


async def _runs_of_effect(session, ctx, effect_id) -> list[dict]:
    return await session.fetch_all(
        "select run.id, run.interaction_id from flow_runs run "
        "join flow_answers answer on answer.id = run.answer_id "
        "where answer.tenant_id = %s and answer.effect_id = %s",
        (ctx.tenant_id, effect_id),
    )


#: A send of an account that needs signing in is asked about after the sign-in.
_SIGNED_OUT = "kazsocial_needs_sign_in({0}.tenant_id, {0}.account_id)"


async def lease_reconciliations(adapter, ctx, *, limit: int = 10) -> list[dict]:
    """The unsettled sends due to be asked about, each leased for its next wait.

    The attempt is counted and the next time stored before anything is asked,
    so a worker that dies while asking still moves towards the bound, and a
    second worker does not ask at the same time. The wait doubles from 30
    seconds up to an hour.
    """

    async def work(session):
        await session.execute(
            "insert into flow_reconciliations (tenant_id, effect_id, account_id) "
            "select answer.tenant_id, answer.effect_id, answer.account_id "
            "from kazsocial_unresolved_effects(%s) open "
            "join flow_answers answer on answer.effect_id = open.id "
            "where answer.tenant_id = %s "
            "on conflict (tenant_id, effect_id) do nothing",
            (ctx.tenant_id, ctx.tenant_id),
        )
        return await session.fetch_all(
            "update flow_reconciliations set attempts = attempts + 1, "
            "next_at = now() + make_interval(secs => least(30 * power(2, attempts), 3600)) "
            "where tenant_id = %s and effect_id in ("
            "select due.effect_id from flow_reconciliations due "
            "join kazsocial_unresolved_effects(%s) open on open.id = due.effect_id "
            "where due.tenant_id = %s and due.ended_at is null and due.next_at <= now() "
            "and open.ask_from <= now() and not " + _SIGNED_OUT.format("due")
            + " order by due.next_at limit %s "
            "for update of due skip locked) "
            "returning effect_id, account_id, attempts",
            (ctx.tenant_id, ctx.tenant_id, ctx.tenant_id, limit),
        )

    return await _db(adapter).transaction(ctx, work)


async def return_reconciliation(adapter, ctx, effect_id) -> None:
    """Give back the attempt a lease counted, when nothing could be asked."""

    async def work(session):
        await session.execute(
            "update flow_reconciliations set attempts = greatest(attempts - 1, 0) "
            "where tenant_id = %s and effect_id = %s and ended_at is null",
            (ctx.tenant_id, effect_id),
        )

    await _db(adapter).transaction(ctx, work)


async def next_reconciliation_at(adapter, ctx) -> datetime | None:
    """When the next unsettled send may be asked about, or None."""

    async def work(session):
        return await session.fetch_value(
            "select min(greatest(open.ask_from, coalesce(asked.next_at, open.ask_from))) "
            "from kazsocial_unresolved_effects(%s) open "
            "join flow_answers answer on answer.effect_id = open.id "
            "left join flow_reconciliations asked "
            "on asked.tenant_id = answer.tenant_id and asked.effect_id = open.id "
            "where answer.tenant_id = %s and asked.ended_at is null and not "
            + _SIGNED_OUT.format("answer"),
            (ctx.tenant_id, ctx.tenant_id),
        )

    return await _db(adapter).transaction(ctx, work)


async def slot_of(adapter, ctx, account_id, post_key: str) -> tuple | None:
    """The answer slot on one message and the journal row it names."""

    async def work(session):
        row = await session.fetch_one(
            "select id, effect_id from flow_answers "
            "where tenant_id = %s and account_id = %s and post_key = %s",
            (ctx.tenant_id, account_id, post_key),
        )
        return None if row is None else (row["id"], row["effect_id"])

    return await _db(adapter).transaction(ctx, work)


async def restore_slot(
    adapter, ctx, answer_id, account_id, post_key: str, effect_id, waiting_run_id,
):
    """The slot of a send that left, put back when an absent answer released it.

    Returns the slot's id, or None when another effect holds the key. A waiting
    run that the answer ended waits again, so its send can settle it.
    """

    async def work(session):
        await session.execute(
            "insert into flow_answers (id, tenant_id, account_id, post_key, effect_id) "
            "values (%s, %s, %s, %s, %s) on conflict do nothing",
            (answer_id, ctx.tenant_id, account_id, post_key, effect_id),
        )
        held = await session.fetch_value(
            "select id from flow_answers where tenant_id = %s and account_id = %s "
            "and post_key = %s and effect_id = %s",
            (ctx.tenant_id, account_id, post_key, effect_id),
        )
        if held is not None and waiting_run_id is not None:
            await session.execute(
                "update flow_runs set status = 'waiting_for_approval', answer_id = %s "
                "where tenant_id = %s and id = %s and status in ('refused', 'failed') "
                "and answer_id is null",
                (held, ctx.tenant_id, waiting_run_id),
            )
        return held

    return await _db(adapter).transaction(ctx, work)


async def held_effect(adapter, ctx, answer_id) -> tuple | None:
    """The journal row an answer slot names, with its state. None before any send."""

    async def work(session):
        row = await session.fetch_one(
            "select effect_id, kazsocial_effect_state(effect_id) as state "
            "from flow_answers where id = %s",
            (answer_id,),
        )
        if row is None or row["effect_id"] is None:
            return None
        return row["effect_id"], str(row["state"] or "")

    return await _db(adapter).transaction(ctx, work)


async def give_up(adapter, ctx, effect_id, account_id, network_id) -> None:
    """The bound is reached: record unknown everywhere and tell staff, once."""

    async def work(session):
        ended = await session.fetch_value(
            "update flow_reconciliations set ended_at = now() "
            "where tenant_id = %s and effect_id = %s and ended_at is null returning effect_id",
            (ctx.tenant_id, effect_id),
        )
        if ended is None:
            return
        await session.fetch_one(
            "select * from kazsocial_apply_reconciliation("
            "%s, %s, %s, %s, 'unknown', null, %s, 'flows.reconciliation', null)",
            (
                ctx.tenant_id, effect_id, account_id, str(network_id),
                " ".join(PERSON_MUST_LOOK),
            ),
        )
        runs = await _runs_of_effect(session, ctx, effect_id)
        for run_id in [row["id"] for row in runs] or [None]:
            await tell_staff(
                session, ctx, "flows.run_unknown", PERSON_MUST_LOOK,
                run_id=run_id, effect_id=effect_id,
            )

    await _db(adapter).transaction(ctx, work)


async def apply_reconciliation(
    adapter, ctx, effect_id, account_id, network_id, result: EffectResult, *,
    checked_by: str, post_key: str | None = None, touched: list | None = None,
) -> EffectRecord:
    """Record one network check and the publication and run that belong to it.

    The database refuses a different account or network, and it leaves a
    finished effect unchanged. This is one transaction.
    """
    if result.effect_id != effect_id:
        raise PolicyRefused(
            "The check names another effect. الفحص يسمي إجراء آخر.",
            policy_id="effects.reconcile",
        )

    async def work(session):
        # Read first: an absent send releases its slot, and the run with it.
        runs = await _runs_of_effect(session, ctx, effect_id)
        try:
            row = await session.fetch_one(
                "select * from kazsocial_apply_reconciliation("
                "%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    ctx.tenant_id, effect_id, account_id, str(network_id),
                    _reconciled_status(result), result.external_id, result.detail,
                    checked_by, post_key,
                ),
            )
        except Exception as exc:
            state = getattr(exc, "sqlstate", None)
            if state == "P0002":
                raise ConfigError("The effect is not stored. الإجراء غير مسجّل.") from None
            if state == "23514":
                raise PolicyRefused(
                    "The reconciliation does not match this effect. "
                    "المصالحة لا تطابق هذا الإجراء.",
                    policy_id="effects.reconcile",
                ) from None
            raise
        if row is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        changed = await session.fetch_value(
            "select current_setting('kazsocial.reconcile_changed', true)",
        )
        if changed == "t" and result.outcome is Outcome.REFUSED:
            for run_id in [item["id"] for item in runs] or [None]:
                await tell_staff(
                    session, ctx, "flows.run_refused", NOT_DELIVERED,
                    run_id=run_id, effect_id=effect_id,
                )
        # The approval, the run, the effect and the publication from one answer.
        await session.fetch_value(
            "select kazsocial_record_due_executions(%s)", (ctx.tenant_id,),
        )
        if touched is not None:
            touched.extend(item["interaction_id"] for item in runs)
        return _effect(row)

    return await _db(adapter).transaction(ctx, work)


async def due_completions(adapter, ctx) -> list[tuple[UUID, str | None]]:
    """Each due approval completion with the account it sends from, oldest first.

    The account is None when the event names no stored interaction.
    """

    async def work(session):
        rows = await session.fetch_all(
            "with due as (select id, subject_id, place "
            "from kazsocial_due_approval_completions(%s) "
            "with ordinality as listed(id, subject_id, place)) "
            "select id, kazsocial_account_of_interaction(%s, subject_id) as account_id "
            "from due order by place",
            (ctx.tenant_id, ctx.tenant_id),
        )
        return [
            (row["id"], None if row["account_id"] is None else str(row["account_id"]))
            for row in rows
        ]

    return await _db(adapter).transaction(ctx, work)
