"""The governor's rules, circuits and decisions in Postgres."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.modules.governor.adapters import rule_sql
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import (
    Circuit,
    CircuitId,
    CircuitStorePort,
    Decision,
    DecisionId,
    DecisionLogPort,
    BlackoutPeriod,
    BlackoutPeriodId,
    CrisisMode,
    EngagementRules,
    Escalation,
    EscalationId,
    EscalationRule,
    EscalationRuleId,
    EscalationState,
    PolicyStorePort,
    PostingCaps,
    QuietHours,
    QuietHoursId,
    SubjectPolicy,
    SubjectPolicyId,
)


class PostgresPolicyStore(Adapter, PolicyStorePort):
    """The governor's rules in Postgres.

    The reads a decision needs are wired (subjects, quiet hours, blackouts,
    posting caps and crisis mode); every save and the escalation methods
    still raise NotWired. A read that fails raises, and the governor denies.
    """

    option_id = "governor.store.postgres"

    async def subject_policies(self, ctx: Context) -> tuple[SubjectPolicy, ...]:
        return await rule_sql.subject_policies(self, ctx)

    async def save_subject_policy(self, ctx: Context, policy: SubjectPolicy) -> SubjectPolicyId:
        self._not_wired()

    async def escalation_rules(self, ctx: Context) -> tuple[EscalationRule, ...]:
        self._not_wired()

    async def save_escalation_rule(self, ctx: Context, rule: EscalationRule) -> EscalationRuleId:
        self._not_wired()

    async def quiet_hours(self, ctx: Context) -> tuple[QuietHours, ...]:
        return await rule_sql.quiet_hours(self, ctx)

    async def save_quiet_hours(self, ctx: Context, quiet: QuietHours) -> QuietHoursId:
        self._not_wired()

    async def blackout_periods(self, ctx: Context, since: datetime | None) -> tuple[BlackoutPeriod, ...]:
        return await rule_sql.blackout_periods(self, ctx, since)

    async def save_blackout_period(self, ctx: Context, period: BlackoutPeriod) -> BlackoutPeriodId:
        self._not_wired()

    async def engagement_rules(self, ctx: Context, account_id: ConnectedAccountId) -> EngagementRules | None:
        self._not_wired()

    async def save_engagement_rules(self, ctx: Context, rules: EngagementRules) -> None:
        self._not_wired()

    async def posting_caps(self, ctx: Context, account_id: ConnectedAccountId) -> PostingCaps | None:
        return await rule_sql.posting_caps(self, ctx, account_id)

    async def save_posting_caps(self, ctx: Context, caps: PostingCaps) -> None:
        self._not_wired()

    async def crisis_mode(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        return await rule_sql.crisis_mode(self, ctx, workspace_id)

    async def set_crisis_mode(self, ctx: Context, mode: CrisisMode) -> None:
        self._not_wired()

    async def raise_escalation(self, ctx: Context, escalation: Escalation) -> EscalationId:
        self._not_wired()

    async def update_escalation(
        self, ctx: Context, escalation_id: EscalationId, state: EscalationState, assignee: MemberId | None
    ) -> None:
        self._not_wired()

    async def escalations(self, ctx: Context, state: EscalationState | None) -> tuple[Escalation, ...]:
        self._not_wired()


class PostgresCircuitStore(Adapter, CircuitStorePort):
    """Circuits in Postgres (``governor_circuits``)."""

    option_id = "governor.circuits.postgres"

    async def circuits(self, ctx: Context, account_id: ConnectedAccountId) -> tuple[Circuit, ...]:
        return await rule_sql.circuits(self, ctx, account_id)

    async def save_circuit(self, ctx: Context, circuit: Circuit) -> CircuitId:
        return await rule_sql.save_circuit(self, ctx, circuit)


class PostgresDecisionLog(Adapter, DecisionLogPort):
    """Decisions in Postgres (``governor_decisions``), kept before anything acts."""

    option_id = "governor.decisions.postgres"

    async def record(self, ctx: Context, decision: Decision) -> DecisionId:
        return await rule_sql.record_decision(self, ctx, decision)

    async def get(self, ctx: Context, decision_id: DecisionId) -> Decision:
        return await rule_sql.get_decision(self, ctx, decision_id)
