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

    async def save_subject_policy(
        self, ctx: Context, policy: SubjectPolicy, version: datetime | None = None,
    ) -> SubjectPolicyId:
        return await rule_sql.save_subject_policy(self, ctx, policy, version)

    async def subject_policy_versions(self, ctx: Context) -> dict[SubjectPolicyId, datetime]:
        return await rule_sql.subject_policy_versions(self, ctx)

    async def escalation_rules(self, ctx: Context) -> tuple[EscalationRule, ...]:
        self._not_wired()

    async def save_escalation_rule(self, ctx: Context, rule: EscalationRule) -> EscalationRuleId:
        self._not_wired()

    async def quiet_hours(self, ctx: Context) -> tuple[QuietHours, ...]:
        return await rule_sql.quiet_hours(self, ctx)

    async def save_quiet_hours(self, ctx: Context, quiet: QuietHours) -> QuietHoursId:
        return await rule_sql.save_quiet_hours(self, ctx, quiet)

    async def blackout_periods(self, ctx: Context, since: datetime | None) -> tuple[BlackoutPeriod, ...]:
        return await rule_sql.blackout_periods(self, ctx, since)

    async def save_blackout_period(self, ctx: Context, period: BlackoutPeriod) -> BlackoutPeriodId:
        return await rule_sql.save_blackout_period(self, ctx, period)

    async def engagement_rules(self, ctx: Context, account_id: ConnectedAccountId) -> EngagementRules | None:
        return await rule_sql.engagement_rules(self, ctx, account_id)

    async def save_engagement_rules(self, ctx: Context, rules: EngagementRules) -> None:
        return await rule_sql.save_engagement_rules(self, ctx, rules)

    async def posting_caps(self, ctx: Context, account_id: ConnectedAccountId) -> PostingCaps | None:
        return await rule_sql.posting_caps(self, ctx, account_id)

    async def save_posting_caps(self, ctx: Context, caps: PostingCaps) -> None:
        return await rule_sql.save_posting_caps(self, ctx, caps)

    async def crisis_mode(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        return await rule_sql.crisis_mode(self, ctx, workspace_id)

    async def set_crisis_mode(self, ctx: Context, mode: CrisisMode) -> None:
        return await rule_sql.set_crisis_mode(self, ctx, mode)

    async def raise_escalation(self, ctx: Context, escalation: Escalation) -> EscalationId:
        return await rule_sql.raise_escalation(self, ctx, escalation)

    async def update_escalation(
        self, ctx: Context, escalation_id: EscalationId, state: EscalationState,
        assignee: MemberId | None, note: str = "",
    ) -> None:
        return await rule_sql.update_escalation(self, ctx, escalation_id, state, assignee, note)

    async def escalations(self, ctx: Context, state: EscalationState | None) -> tuple[Escalation, ...]:
        return await rule_sql.escalations(self, ctx, state)

    async def allowed_since(self, ctx: Context, account_id: ConnectedAccountId, since) -> tuple[tuple, ...]:
        return await rule_sql.allowed_since(self, ctx, account_id, since)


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
