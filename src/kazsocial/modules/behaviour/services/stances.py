"""Stances: the organisation's declared views. The agent never invents an opinion.

With no stance on a subject, the agent has no opinion on it: it declines, or
hands the conversation to a person. Port from Kazma (same author):
``kazma-core/kazma_core/x_api/stance.py``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.behaviour.ports import BehaviourStorePort, Stance, StanceId


class StanceService:
    """Finds the declared stance on a subject, or says there is none."""

    def __init__(self, store: BehaviourStorePort) -> None:
        self._store = store

    async def stance_for(self, ctx: Context, account_id: ConnectedAccountId, text: str) -> Stance | None:
        """The stance whose subject *text* is about (folded words, both languages), or None."""
        not_wired("behaviour.stances")

    async def declare(self, ctx: Context, stance: Stance) -> StanceId:
        """Declare or change a stance; the member who declared it is recorded."""
        not_wired("behaviour.stances.declare")

    async def no_opinion_reply(self, ctx: Context, account_id: ConnectedAccountId, locale: Locale) -> str:
        """What the account says when it has no stance: a declining template, never a guess."""
        not_wired("behaviour.stances.no_opinion")
