"""Occasions: Ramadan, the Eids, national days and mourning, for tone, greetings and timing.

What staff confirmed or wrote down is taken first. A date worked out by the
calendar is only an expectation: it is shown, and changes nothing by itself.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import QuietHours
from kazsocial.modules.behaviour.ports import (
    BehaviourStorePort,
    Occasion,
    OccasionSourcePort,
    TemplateKind,
)

#: How far an announced date may sit from the expected one and still replace it.
_NEAR = timedelta(days=10)


class OccasionService:
    """Knows today's occasions and what they change."""

    def __init__(self, sources: tuple[OccasionSourcePort, ...], store: BehaviourStorePort) -> None:
        self._sources = sources
        self._store = store

    async def current(self, ctx: Context, day: date, country: str | None) -> tuple[Occasion, ...]:
        """The occasions on *day*: the confirmed ones, then expectations nobody has replaced."""
        written = await self._store.confirmed_occasions(ctx, day - _NEAR, day + _NEAR, country)
        announced = {o.kind for o in written}
        found = [o for o in written if o.start <= day <= o.end]
        for source in self._sources:
            found += [o for o in await source.occasions(ctx, day, day, country) if o.kind not in announced]
        return tuple(found)

    async def confirm(self, ctx: Context, occasion: Occasion) -> UUID:
        """Staff write down an announced date, or an occasion of their own. Its id."""
        return await self._store.save_occasion(
            ctx, new_id(), replace(occasion, confirmed=True, version=""))

    async def change(self, ctx: Context, occasion: Occasion) -> None:
        """Change a written occasion, as ``current`` or the store gave it."""
        if occasion.id is None or not occasion.version:
            raise RefusedBeforeEffect("There is no such record. لا يوجد سجل كهذا.", reason="not_found")
        await self._store.save_occasion(ctx, occasion.id, replace(occasion, confirmed=True))

    async def remove(self, ctx: Context, occasion_id: UUID, version: str) -> None:
        """Remove a written occasion; the calendar's expectation shows again."""
        await self._store.archive(ctx, "behaviour_occasions", occasion_id, version=version)

    async def greeting(self, ctx: Context, occasion: Occasion, locale: Locale) -> str:
        """The organisation's greeting template for *occasion*."""
        if not occasion.confirmed:
            raise RefusedBeforeEffect(
                "Confirm the date first. أكّد التاريخ أولًا.", reason="not_confirmed")
        for template in await self._store.response_templates(ctx, TemplateKind.GREETING):
            if template.occasion is occasion.kind:
                return template.text.text(locale)
        raise RefusedBeforeEffect(
            "No greeting is written for this occasion. لا توجد تهنئة مكتوبة لهذه المناسبة.",
            reason="no_template")

    async def ramadan_hours(
        self, ctx: Context, account_id: ConnectedAccountId, year: int
    ) -> tuple[QuietHours, ...]:
        """The account's posting hours during Ramadan (after iftar, before suhoor), as quiet-hours rules."""
        not_wired("behaviour.occasions.ramadan_hours")
