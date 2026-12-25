"""Flows and runs in Postgres, and this module's part of the forget path.

A person's request reaches ``flows`` and ``flow_runs``; answer slots go with the
message's tombstone. Erasure comes after the forget ledger records the request. Retention of
an interaction does not remove ``flow_answers``. A forget, or a deletion of
the content on the network, does, by the keyed digest. Retention of the data
class ``flows`` is the privacy rule for these tables.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Mapping
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.modules.flows.adapters import flow_sql
from kazsocial.modules.conversations.ports import ConnectedAccountId, InteractionId
from kazsocial.modules.flows.ports import (
    Flow,
    FlowAnswer,
    FlowId,
    FlowRun,
    FlowRunId,
    FlowRunStatus,
    FlowStatus,
    FlowStorePort,
)
from kazsocial.modules.privacy.ports import (
    DataClass,
    DataSubject,
    ErasurePort,
    ErasureReport,
    network_key,
)


class PostgresFlowStore(Adapter, FlowStorePort, ErasurePort):
    """Flows in Postgres. The path's methods run; the rest raise NotWired."""

    option_id = "flows.store.postgres"

    async def create_flow(self, ctx: Context, flow: Flow) -> FlowId:
        return await flow_sql.create_flow(self, ctx, flow)

    async def get_flow(self, ctx: Context, flow_id: FlowId) -> Flow | None:
        return await flow_sql.get_flow(self, ctx, flow_id)

    async def list_flows(self, ctx: Context, *, status: FlowStatus | None = None) -> list[Flow]:
        return await flow_sql.list_flows(self, ctx, status=status)

    async def update_flow(self, ctx: Context, flow: Flow) -> None:
        await flow_sql.update_flow(self, ctx, flow)

    async def set_status(self, ctx: Context, flow_id: FlowId, status: FlowStatus) -> None:
        await flow_sql.set_status(self, ctx, flow_id, status)

    async def start_run(self, ctx: Context, run: FlowRun) -> FlowRunId:
        return await flow_sql.start_run(self, ctx, run)

    async def start_reply(
        self, ctx: Context, run: FlowRun, answer: FlowAnswer, policy_id=None, asked_by=None,
        send_at=None,
    ) -> FlowRunId:
        return await flow_sql.start_reply(
            self, ctx, run, answer, policy_id=policy_id, asked_by=asked_by, send_at=send_at,
        )

    async def send_time(self, ctx: Context, run_id: FlowRunId) -> tuple:
        return await flow_sql.send_time(self, ctx, run_id)

    async def mark_due(self, ctx: Context, run_id: FlowRunId) -> None:
        await flow_sql.mark_due(self, ctx, run_id)

    async def change_send_time(self, ctx: Context, run_id: FlowRunId, at) -> bool:
        return await flow_sql.change_send_time(self, ctx, run_id, at)

    async def waiting_of_draft(self, ctx: Context, draft_id) -> FlowRunId | None:
        return await flow_sql.waiting_of_draft(self, ctx, draft_id)

    async def finish_waiting(
        self, ctx: Context, run_id: FlowRunId, decision_id, status: FlowRunStatus,
    ) -> None:
        await flow_sql.finish_waiting(self, ctx, run_id, decision_id, status)

    async def release_answer(
        self, ctx: Context, account_id: ConnectedAccountId, post_key: str,
        effect_id: UUID | None = None, waiting_run_id: UUID | None = None,
    ) -> None:
        await flow_sql.release_answer(
            self, ctx, account_id, post_key, effect_id, waiting_run_id,
        )

    async def forget_answer(self, ctx: Context, post_key: str) -> int:
        self._not_wired()

    async def set_waiting_request(
        self, ctx: Context, run_id: FlowRunId, request_id, policy_id,
    ) -> None:
        await flow_sql.set_waiting_request(self, ctx, run_id, request_id, policy_id)

    async def mark_cards_sent(self, ctx: Context, run_id: FlowRunId, *, note: str = "") -> None:
        await flow_sql.mark_cards_sent(self, ctx, run_id, note=note)

    async def waiting_runs_without_cards(
        self, ctx: Context, *, now=None, limit: int = 50,
    ) -> list[FlowRun]:
        return await flow_sql.waiting_runs_without_cards(self, ctx, now=now, limit=limit)

    async def held_since(self, ctx: Context, interaction_id, until=None) -> datetime | None:
        return await flow_sql.held_since(self, ctx, interaction_id, until)

    async def next_card_attempt_at(self, ctx: Context) -> datetime | None:
        return await flow_sql.next_card_attempt_at(self, ctx)

    async def record_card_fault(
        self, ctx: Context, run_id: FlowRunId, *, attempts: int,
        next_attempt_at, error: str,
    ) -> None:
        await flow_sql.record_card_fault(
            self, ctx, run_id, attempts=attempts, next_attempt_at=next_attempt_at,
            error=error,
        )

    async def get_run(self, ctx: Context, run_id: FlowRunId) -> FlowRun | None:
        return await flow_sql.get_run(self, ctx, run_id)

    async def runs_for_interaction(self, ctx: Context, interaction_id: InteractionId) -> list[FlowRun]:
        return await flow_sql.runs_for_interaction(self, ctx, interaction_id)

    async def unsettled(self, ctx: Context, effect_ids: list) -> dict:
        async def work(session):
            return await session.fetch_all(
                "select r.effect_id, r.attempts, r.ended_at, run.draft_id "
                "from flow_reconciliations r "
                "left join flow_answers a on a.tenant_id = r.tenant_id and a.effect_id = r.effect_id "
                "left join flow_runs run on run.tenant_id = a.tenant_id and run.answer_id = a.id "
                "where r.tenant_id = %s and r.effect_id = any(%s::uuid[])",
                (ctx.tenant_id, list(effect_ids)),
            )

        return {row["effect_id"]: dict(row) for row in await self._run(ctx, work)}

    async def _run(self, ctx: Context, work):
        return await flow_sql._db(self).transaction(ctx, work)

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        key = network_key(subject)
        if key is None:
            return []

        async def work(session):
            found = []
            for table in ("flow_runs", "flows"):
                total = await session.fetch_value(
                    f"select count(*) from {table} where tenant_id = %s "
                    "and person_id in (select kazsocial_subject_people(%s, %s, %s))",
                    (ctx.tenant_id, ctx.tenant_id, *key))
                found.append(ErasureReport(DataClass.FLOWS, table, total or 0))
            return found

        return await self._run(ctx, work)

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        key = network_key(subject)

        async def work(session):
            if key is None:
                return []
            mine = "tenant_id = %s and person_id in (select kazsocial_subject_people(%s, %s, %s))"
            params = (ctx.tenant_id, ctx.tenant_id, *key)
            rows = [("flow_run", row) for row in await session.fetch_all(
                f"select action_id, status, created_at from flow_runs where {mine}", params)]
            rows += [("flow", row) for row in await session.fetch_all(
                f"select name, subject, status, created_at from flows where {mine}", params)]
            return rows

        found = await self._run(ctx, work)

        async def stream() -> AsyncIterator[bytes]:
            for what, row in found:
                line = {"record": what, **dict(row)}
                yield json.dumps(line, ensure_ascii=False, default=str).encode() + b"\n"

        return stream()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        """A flow made for this person stops and loses its words; their runs lose error text.

        The database is asked what a hold keeps, so *held* is not read.
        """
        key = network_key(subject)
        if key is None:
            return []

        async def work(session):
            free = (
                "tenant_id = %s and person_id in (select p from kazsocial_subject_people("
                "%s, %s, %s) as p where not kazsocial_legal_hold_keeps("
                "%s, 'flows', kazsocial_person_digest(%s, p)))")
            params = (ctx.tenant_id, ctx.tenant_id, *key, ctx.tenant_id, ctx.tenant_id)
            runs = await session.execute(
                f"update flow_runs set card_last_error = '' where {free}", params)
            flows = await session.execute(
                f"update flows set status = 'archived', name = '', subject = '' where {free}",
                params)
            return [
                ErasureReport(DataClass.FLOWS, "flow_runs", runs),
                ErasureReport(DataClass.FLOWS, "flows", flows),
            ]

        return await self._run(ctx, work)

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        return 0  # nothing here states a fact about the person

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        return 0  # a restricted person is refused by conversations, which flows ask

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        return ErasureReport(data_class, "flow_runs", 0)

    async def covered_tables(self, ctx: Context) -> list[str]:
        return ["flows", "flow_runs"]
