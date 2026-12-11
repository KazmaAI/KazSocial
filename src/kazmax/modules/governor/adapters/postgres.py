"""The governor's rules in Postgres: subjects, escalation, timing, engagement, caps and crisis."""

from __future__ import annotations

from datetime import datetime

from kazmax.kernel.base import Adapter
from kazmax.kernel.context import Context
from kazmax.kernel.ids import MemberId, WorkspaceId
from kazmax.modules.conversations.ports import ConnectedAccountId
from kazmax.modules.governor.ports import (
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
    """The governor's rules in Postgres. Stub: every method raises NotWired.

    subject_policies, escalation_rules, escalations, quiet_hours, blackout_periods, engagement_rules,
    posting_caps and crisis_modes.
    """

    option_id = "governor.store.postgres"

    async def subject_policies(self, ctx: Context) -> tuple[SubjectPolicy, ...]:
        self._not_wired()

    async def save_subject_policy(self, ctx: Context, policy: SubjectPolicy) -> SubjectPolicyId:
        self._not_wired()

    async def escalation_rules(self, ctx: Context) -> tuple[EscalationRule, ...]:
        self._not_wired()

    async def save_escalation_rule(self, ctx: Context, rule: EscalationRule) -> EscalationRuleId:
        self._not_wired()

    async def quiet_hours(self, ctx: Context) -> tuple[QuietHours, ...]:
        self._not_wired()

    async def save_quiet_hours(self, ctx: Context, quiet: QuietHours) -> QuietHoursId:
        self._not_wired()

    async def blackout_periods(self, ctx: Context, since: datetime | None) -> tuple[BlackoutPeriod, ...]:
        self._not_wired()

    async def save_blackout_period(self, ctx: Context, period: BlackoutPeriod) -> BlackoutPeriodId:
        self._not_wired()

    async def engagement_rules(self, ctx: Context, account_id: ConnectedAccountId) -> EngagementRules | None:
        self._not_wired()

    async def save_engagement_rules(self, ctx: Context, rules: EngagementRules) -> None:
        self._not_wired()

    async def posting_caps(self, ctx: Context, account_id: ConnectedAccountId) -> PostingCaps | None:
        self._not_wired()

    async def save_posting_caps(self, ctx: Context, caps: PostingCaps) -> None:
        self._not_wired()

    async def crisis_mode(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        self._not_wired()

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
