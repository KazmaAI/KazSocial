"""Personas, brand voices, reply styles and templates, and the profile an account speaks with."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual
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
)


class BehaviourService:
    """Reads and changes how an account speaks."""

    def __init__(self, store: BehaviourStorePort) -> None:
        self._store = store

    async def profile_for(
        self, ctx: Context, account_id: ConnectedAccountId, at: datetime
    ) -> BehaviourProfile:
        """Everything that applies to an account at a time, with today's occasions."""
        not_wired("behaviour.profile")

    async def save_persona(self, ctx: Context, persona: Persona) -> PersonaId:
        """Add or change a persona."""
        not_wired("behaviour.personas")

    async def save_brand_voice(self, ctx: Context, voice: BrandVoice) -> BrandVoiceId:
        """Add or change a brand voice or one of its occasion variants."""
        not_wired("behaviour.brand_voice")

    async def save_reply_style(self, ctx: Context, style: ReplyStyle) -> ReplyStyleId:
        """Add or change a reply style."""
        not_wired("behaviour.reply_styles")

    async def save_template(self, ctx: Context, template: ResponseTemplate) -> ResponseTemplateId:
        """Add or change a response template, in both languages."""
        not_wired("behaviour.response_templates")

    async def archive(self, ctx: Context, kind: str, record_id: UUID) -> None:
        """Archive a behaviour record; it stops applying at once."""
        not_wired("behaviour.archive")

    async def automation_disclosure(self, ctx: Context, account_id: ConnectedAccountId) -> Bilingual | None:
        """The notice an automated account shows, as X's automation rules require."""
        not_wired("behaviour.automation_disclosure")
