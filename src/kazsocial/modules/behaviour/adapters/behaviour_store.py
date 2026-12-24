"""Behaviour rules in Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.behaviour.ports import (
    BehaviourProfile,
    BehaviourStorePort,
    BrandVoice,
    BrandVoiceId,
    Persona,
    PersonaId,
    ReplyStyle,
    ReplyStyleId,
    ResponseTemplate,
    ResponseTemplateId,
    Stance,
    StanceId,
    TemplateKind,
)


class PostgresBehaviourStore(Adapter, BehaviourStorePort):
    """Behaviour rules in Postgres. Stub: every method raises NotWired.

    personas, brand_voices, stances, subject_policies, reply_styles, response_templates,
    escalation_rules, quiet_hours and blackout_periods, through the platform's DatabasePort.
    """

    option_id = "behaviour.store.postgres"

    async def profile(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> BehaviourProfile:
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

    async def archive(self, ctx: Context, kind: str, record_id: UUID) -> None:
        self._not_wired()
