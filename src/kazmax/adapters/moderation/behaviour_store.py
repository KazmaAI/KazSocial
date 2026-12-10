"""Behaviour rules in Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.ids import MemberId, WorkspaceId
from kazmax.kernel.base import Adapter
from kazmax.ports.behaviour import (
    BehaviourProfile,
    BehaviourStorePort,
    BlackoutPeriod,
    BlackoutPeriodId,
    BrandVoice,
    BrandVoiceId,
    CrisisMode,
    EngagementRules,
    Escalation,
    EscalationId,
    EscalationRule,
    EscalationRuleId,
    EscalationState,
    Persona,
    PersonaId,
    PostingCaps,
    QuietHours,
    QuietHoursId,
    ReplyStyle,
    ReplyStyleId,
    ResponseTemplate,
    ResponseTemplateId,
    Stance,
    StanceId,
    SubjectPolicy,
    SubjectPolicyId,
    TemplateKind,
)
from kazmax.ports.x import XAccountId


class PostgresBehaviourStore(Adapter, BehaviourStorePort):
    """Behaviour rules in Postgres. Stub: every method raises NotWired.

    personas, brand_voices, stances, subject_policies, reply_styles, response_templates,
    escalation_rules, quiet_hours and blackout_periods, through the platform's DatabasePort.
    """

    option_id = "behaviour.store.postgres"

    async def profile(self, ctx: Context, x_account_id: XAccountId, at: datetime) -> BehaviourProfile:
        self._not_wired()

    async def personas(self, ctx: Context) -> tuple[Persona, ...]:
        self._not_wired()

    async def save_persona(self, ctx: Context, persona: Persona) -> PersonaId:
        self._not_wired()

    async def brand_voices(self, ctx: Context) -> tuple[BrandVoice, ...]:
        self._not_wired()

    async def save_brand_voice(self, ctx: Context, voice: BrandVoice) -> BrandVoiceId:
        self._not_wired()

    async def stances(self, ctx: Context) -> tuple[Stance, ...]:
        self._not_wired()

    async def save_stance(self, ctx: Context, stance: Stance) -> StanceId:
        self._not_wired()

    async def subject_policies(self, ctx: Context) -> tuple[SubjectPolicy, ...]:
        self._not_wired()

    async def save_subject_policy(self, ctx: Context, policy: SubjectPolicy) -> SubjectPolicyId:
        self._not_wired()

    async def reply_styles(self, ctx: Context) -> tuple[ReplyStyle, ...]:
        self._not_wired()

    async def save_reply_style(self, ctx: Context, style: ReplyStyle) -> ReplyStyleId:
        self._not_wired()

    async def response_templates(
        self, ctx: Context, kind: TemplateKind | None
    ) -> tuple[ResponseTemplate, ...]:
        self._not_wired()

    async def save_response_template(self, ctx: Context, template: ResponseTemplate) -> ResponseTemplateId:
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

    async def archive(self, ctx: Context, kind: str, record_id: UUID) -> None:
        self._not_wired()

    async def engagement_rules(self, ctx: Context, x_account_id: XAccountId) -> EngagementRules | None:
        self._not_wired()

    async def save_engagement_rules(self, ctx: Context, rules: EngagementRules) -> None:
        self._not_wired()

    async def posting_caps(self, ctx: Context, x_account_id: XAccountId) -> PostingCaps | None:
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
