"""Occasions: Ramadan, the Eids, national days and mourning, for tone, greetings and timing."""

from __future__ import annotations

from datetime import date

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import QuietHours
from kazsocial.modules.behaviour.ports import BehaviourStorePort, Occasion, OccasionSourcePort


class OccasionService:
    """Knows today's occasions and what they change."""

    def __init__(self, sources: tuple[OccasionSourcePort, ...], store: BehaviourStorePort) -> None:
        self._sources = sources
        self._store = store

    async def current(self, ctx: Context, day: date, country: str | None) -> tuple[Occasion, ...]:
        """The occasions on *day*, from every source, announced dates first."""
        not_wired("behaviour.occasions")

    async def greeting(self, ctx: Context, occasion: Occasion, locale: Locale) -> str:
        """The organisation's greeting template for *occasion*."""
        not_wired("behaviour.occasions.greeting")

    async def ramadan_hours(
        self, ctx: Context, account_id: ConnectedAccountId, year: int
    ) -> tuple[QuietHours, ...]:
        """The account's posting hours during Ramadan (after iftar, before suhoor), as quiet-hours rules."""
        not_wired("behaviour.occasions.ramadan_hours")
