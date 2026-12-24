"""Style: reply styles, templates, brand voice, emoji, hashtag and link rules, disclaimers, occasions."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.behaviour.ports import DraftKind, ReviewFinding
from kazsocial.modules.behaviour.ports import (
    BehaviourProfile,
    BehaviourStorePort,
    BrandVoice,
    ReplyStyle,
    ResponseTemplateId,
    TemplateKind,
)
from kazsocial.modules.models.ports import ChatModelPort


class StyleService:
    """Shapes a draft to the account's voice and rules."""

    def __init__(self, store: BehaviourStorePort, models: ChatModelPort) -> None:
        self._store = store
        self._models = models

    async def choose_style(self, ctx: Context, profile: BehaviourProfile, kind: DraftKind) -> ReplyStyle:
        """The reply style for this kind of draft."""
        not_wired("behaviour.reply_style")

    async def fill_template(
        self, ctx: Context, template_id: ResponseTemplateId, variables: Mapping[str, str], locale: Locale
    ) -> str:
        """A template's text in *locale*, with its blanks filled."""
        not_wired("behaviour.templates.fill")

    async def check_voice(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Where *text* leaves the brand voice: avoided words, tone, length."""
        not_wired("behaviour.brand_voice.check")

    async def check_emoji(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Whether *text*'s emoji follow the voice's emoji rule."""
        not_wired("behaviour.policy.emoji")

    async def check_hashtags(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Whether *text*'s hashtags are allowed (folded comparison)."""
        not_wired("behaviour.policy.hashtags")

    async def check_links(self, ctx: Context, text: str, voice: BrandVoice) -> tuple[ReviewFinding, ...]:
        """Whether *text*'s links are allowed by the voice; their safety is moderation's check."""
        not_wired("behaviour.policy.links")

    async def add_disclaimer(self, ctx: Context, text: str, kind: TemplateKind, locale: Locale) -> str:
        """*text* with the legal disclaimer its subject needs."""
        not_wired("behaviour.disclaimers")

    async def occasion_voice(self, ctx: Context, profile: BehaviourProfile) -> BrandVoice | None:
        """The voice variant for today's occasion (Ramadan, Eid, a national day, mourning)."""
        not_wired("behaviour.occasion_tone")
