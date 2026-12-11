"""Escalation: handing a conversation to a person (complaints, legal, crisis, VIP, threats).

An escalated conversation gets no automatic reply until a person acts, unless
the rule names a holding statement. Raising one writes ``escalation.raised``.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import MemberId
from kazmax.ports.behaviour import BehaviourStorePort, Escalation, EscalationId, EscalationRule
from kazmax.modules.moderation.ports import CheckResult
from kazmax.ports.x import XAccountId


class EscalationService:
    """Decides when a person must take over, and tracks the hand-over."""

    def __init__(self, store: BehaviourStorePort) -> None:
        self._store = store

    async def evaluate(
        self, ctx: Context, x_account_id: XAccountId, text: str, signals: tuple[CheckResult, ...]
    ) -> tuple[EscalationRule, ...]:
        """The rules a conversation meets, most urgent first."""
        not_wired("behaviour.escalation.evaluate")

    async def raise_escalation(self, ctx: Context, escalation: Escalation) -> EscalationId:
        """Hand a conversation to the rule's role, through notifications."""
        not_wired("behaviour.escalation.raise")

    async def acknowledge(self, ctx: Context, escalation_id: EscalationId, member: MemberId) -> None:
        """A person takes the conversation."""
        not_wired("behaviour.escalation.acknowledge")

    async def resolve(self, ctx: Context, escalation_id: EscalationId, note: str) -> None:
        """The conversation is handled."""
        not_wired("behaviour.escalation.resolve")

    async def overdue(self, ctx: Context) -> tuple[Escalation, ...]:
        """Escalations past their response time, for a reminder or the next role."""
        not_wired("behaviour.escalation.response_time")
