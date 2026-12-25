"""Escalation: handing a conversation to a person (complaints, legal, crisis, VIP, threats).

An escalated conversation gets no automatic reply until a person acts, unless
the rule names a holding statement. Raising one writes ``escalation.raised``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import (
    Escalation,
    EscalationId,
    EscalationRule,
    EscalationState,
    PolicyStorePort,
)
from kazsocial.modules.moderation.ports import CheckResult


class EscalationService:
    """Decides when a person must take over, and tracks the hand-over."""

    def __init__(self, store: PolicyStorePort) -> None:
        self._store = store

    async def evaluate(
        self, ctx: Context, account_id: ConnectedAccountId, text: str, signals: tuple[CheckResult, ...]
    ) -> tuple[EscalationRule, ...]:
        """The rules a conversation meets, most urgent first."""
        not_wired("governor.escalation.evaluate")

    async def raise_escalation(self, ctx: Context, escalation: Escalation) -> EscalationId:
        """Hand a conversation to a person. No reply leaves on its own while it is unfinished."""
        ctx.require("escalation.manage")
        if escalation.state is not EscalationState.OPEN or not escalation.reason.strip():
            raise ConfigError("A new escalation is open and says why. التصعيد الجديد مفتوح ويذكر سببه.")
        return await self._store.raise_escalation(ctx, escalation)

    async def acknowledge(self, ctx: Context, escalation_id: EscalationId, member: MemberId) -> None:
        """A person takes the conversation."""
        ctx.require("escalation.manage")
        await self._store.update_escalation(ctx, escalation_id, EscalationState.ACKNOWLEDGED, member)

    async def resolve(self, ctx: Context, escalation_id: EscalationId, note: str) -> None:
        """The conversation is handled."""
        ctx.require("escalation.manage")
        if not note.strip():
            raise ConfigError("Say how it was handled. اذكر كيف عولج.")
        await self._store.update_escalation(ctx, escalation_id, EscalationState.RESOLVED, None, note)

    async def unfinished(self, ctx: Context) -> tuple[Escalation, ...]:
        """The open and acknowledged escalations, oldest first."""
        ctx.require("escalation.view")
        return await self._store.escalations(ctx, None)

    async def overdue(self, ctx: Context) -> tuple[Escalation, ...]:
        """Escalations past their response time, for a reminder or the next role."""
        not_wired("governor.escalation.response_time")
