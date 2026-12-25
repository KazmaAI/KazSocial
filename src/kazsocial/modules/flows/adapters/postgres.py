"""Flows and runs in Postgres, and this module's part of the forget path.

Stub: every method raises NotWired. Erasure reaches ``flows``, ``flow_runs``
and ``flow_answers`` after the forget ledger records the request. Retention of
an interaction does not remove ``flow_answers``. A forget, or a deletion of
the content on the network, does, by the keyed digest. Retention of the data
class ``flows`` is the privacy rule for these tables.
"""

from __future__ import annotations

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
from kazsocial.modules.privacy.ports import DataClass, DataSubject, ErasurePort, ErasureReport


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
    ) -> FlowRunId:
        return await flow_sql.start_reply(
            self, ctx, run, answer, policy_id=policy_id, asked_by=asked_by,
        )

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

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        self._not_wired()

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        self._not_wired()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        self._not_wired()

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        self._not_wired()

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        self._not_wired()

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        self._not_wired()

    async def covered_tables(self, ctx: Context) -> list[str]:
        self._not_wired()
