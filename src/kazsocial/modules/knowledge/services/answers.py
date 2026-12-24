"""The approved answers library: answers a person signed off, in both languages."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.knowledge.ports import (
    ApprovedAnswer,
    ApprovedAnswerId,
    KnowledgeIndexPort,
    KnowledgeStorePort,
)


class ApprovedAnswerService:
    """Proposes, approves, matches and withdraws approved answers."""

    def __init__(self, store: KnowledgeStorePort, index: KnowledgeIndexPort) -> None:
        self._store = store
        self._index = index

    async def propose(self, ctx: Context, questions: tuple[str, ...], answer: Bilingual) -> ApprovedAnswerId:
        """Add an answer as a draft for approval."""
        not_wired("knowledge.answers.propose")

    async def approve(self, ctx: Context, answer_id: ApprovedAnswerId, by: MemberId) -> None:
        """Approve an answer; it becomes searchable and quotable."""
        not_wired("knowledge.answers.approve")

    async def withdraw(self, ctx: Context, answer_id: ApprovedAnswerId) -> None:
        """Withdraw an answer; it leaves search at once."""
        not_wired("knowledge.answers.withdraw")

    async def match(self, ctx: Context, question: str, language: str | None) -> ApprovedAnswer | None:
        """The approved answer for *question*, when one fits well enough."""
        not_wired("knowledge.answers.match")

    async def from_approved_reply(
        self, ctx: Context, question: str, reply: str, language: str
    ) -> ApprovedAnswerId:
        """Propose a reply a person approved on X as a library answer."""
        not_wired("knowledge.answers.from_approved_reply")
