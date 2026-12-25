"""Stances: the organisation's declared views. The agent never invents an opinion.

With no stance on a subject, the agent has no opinion on it: it declines, or
hands the conversation to a person. A view is the organisation's own words,
quoted as written. Port from Kazma (same author):
``kazma-core/kazma_core/x_api/stance.py``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.behaviour import defaults
from kazsocial.modules.behaviour.ports import (
    BehaviourStorePort,
    Stance,
    StanceDisclosure,
    StanceId,
    TemplateKind,
)
from kazsocial.modules.behaviour.words import mentions


class StanceService:
    """Finds the declared stance on a subject, or says there is none."""

    def __init__(self, store: BehaviourStorePort) -> None:
        self._store = store

    async def stance_for(self, ctx: Context, account_id: ConnectedAccountId, text: str) -> Stance | None:
        """The stance whose subject *text* is about (folded words, both languages), or None.

        Where several fit, one that says "no comment" wins.
        """
        now = datetime.now(UTC)
        found = [
            stance for stance in await self._store.stances(ctx)
            if not stance.archived
            and (stance.valid_from is None or stance.valid_from <= now)
            and (stance.valid_to is None or now < stance.valid_to)
            and any(mentions(text, term) for term in (stance.subject, *stance.terms))
        ]
        found.sort(key=lambda s: s.disclosure is not StanceDisclosure.DECLINE)
        return found[0] if found else None

    async def declare(self, ctx: Context, stance: Stance) -> StanceId:
        """Declare or change a stance; the member who declared it is recorded."""
        return await self._store.save_stance(ctx, stance)

    async def no_opinion_reply(self, ctx: Context, account_id: ConnectedAccountId, locale: Locale) -> str:
        """What the account says when it has no stance: a declining template, never a guess."""
        written = await self._store.response_templates(ctx, TemplateKind.REPLY)
        for template in (*written, *defaults.templates()):
            if template.name == defaults.NO_OPINION:
                return template.text.text(locale)
        return ""
