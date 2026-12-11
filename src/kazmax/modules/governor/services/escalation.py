"""Escalation: handing a conversation to a person (complaints, legal, crisis, VIP, threats).

An escalated conversation gets no automatic reply until a person acts, unless
the rule names a holding statement. Raising one writes ``escalation.raised``.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import MemberId
from kazmax.modules.conversations.ports import ConnectedAccountId
from kazmax.modules.governor.ports import Escalation, EscalationId, EscalationRule, PolicyStorePort
from kazmax.modules.moderation.ports import CheckResult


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
        """Hand a conversation to the rule's role, through notifications."""
        not_wired("governor.escalation.raise")

    async def acknowledge(self, ctx: Context, escalation_id: EscalationId, member: MemberId) -> None:
        """A person takes the conversation."""
        not_wired("governor.escalation.acknowledge")

    async def resolve(self, ctx: Context, escalation_id: EscalationId, note: str) -> None:
        """The conversation is handled."""
        not_wired("governor.escalation.resolve")

    async def overdue(self, ctx: Context) -> tuple[Escalation, ...]:
        """Escalations past their response time, for a reminder or the next role."""
        not_wired("governor.escalation.response_time")
