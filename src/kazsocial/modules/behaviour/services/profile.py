"""Personas, brand voices, reply styles and templates, and the profile an account speaks with.

Every change goes to the store, which admits only a member with the right and
keeps it as a new version. Nothing here takes a person's message.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.behaviour import defaults
from kazsocial.modules.behaviour.ports import (
    BehaviourProfile,
    BehaviourStorePort,
    BrandVoice,
    BrandVoiceId,
    Persona,
    PersonaId,
    RecordVersion,
    ReplyStyle,
    ReplyStyleId,
    ResponseTemplate,
    ResponseTemplateId,
)
from kazsocial.modules.behaviour.services.occasions import OccasionService
from kazsocial.modules.behaviour.services.style import occasion_variant


class BehaviourService:
    """Reads and changes how an account speaks."""

    def __init__(self, store: BehaviourStorePort, occasions: OccasionService | None = None) -> None:
        self._store = store
        self._occasions = occasions

    async def profile_for(
        self, ctx: Context, account_id: ConnectedAccountId, at: datetime
    ) -> BehaviourProfile:
        """Everything that applies to an account at a time, with the day's occasions and their voice."""
        profile = await self._store.profile(ctx, account_id, at)
        if self._occasions is None:
            return profile
        profile = replace(profile, occasions=await self._occasions.current(ctx, at.date(), None))
        return replace(profile, voice=await occasion_variant(ctx, self._store, profile))

    async def save_persona(self, ctx: Context, persona: Persona) -> PersonaId:
        """Add or change a persona."""
        return await self._store.save_persona(ctx, persona)

    async def save_brand_voice(self, ctx: Context, voice: BrandVoice) -> BrandVoiceId:
        """Add or change a brand voice or one of its occasion variants."""
        return await self._store.save_brand_voice(ctx, voice)

    async def save_reply_style(self, ctx: Context, style: ReplyStyle) -> ReplyStyleId:
        """Add or change a reply style."""
        return await self._store.save_reply_style(ctx, style)

    async def save_template(self, ctx: Context, template: ResponseTemplate) -> ResponseTemplateId:
        """Add or change a response template, in both languages."""
        return await self._store.save_response_template(ctx, template)

    async def archive(self, ctx: Context, kind: str, record_id: UUID) -> None:
        """Archive a behaviour record; it stops applying at once."""
        await self._store.archive(ctx, kind, record_id)

    async def history(self, ctx: Context, kind: str, record_id: UUID) -> tuple[RecordVersion, ...]:
        """Who changed a record and when."""
        return await self._store.versions(ctx, kind, record_id)

    async def restore(self, ctx: Context, kind: str, record_id: UUID, version: int) -> None:
        """Bring an earlier version back, as a new version."""
        await self._store.restore(ctx, kind, record_id, version)

    async def automation_disclosure(self, ctx: Context, account_id: ConnectedAccountId) -> Bilingual | None:
        """The notice an automated account shows, as X's automation rules require; never missing."""
        profile = await self._store.profile(ctx, account_id, datetime.now().astimezone())
        own = None if profile.persona is None else profile.persona.automation_disclosure
        return own or defaults.persona().automation_disclosure
