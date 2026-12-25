"""The approved answers library: answers a person signed off, in both languages.

Making an answer from a reply on a network is not wired: it would keep a
person's words, which no forget or deletion path of this module reaches.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.text import fold
from kazsocial.modules.knowledge.ports import (
    AnswerState,
    ApprovedAnswer,
    ApprovedAnswerId,
    IndexedKind,
    IndexQuery,
    KnowledgeIndexPort,
    KnowledgeStorePort,
)
from kazsocial.modules.tenancy.ports import PageRequest

#: How much of two questions' words must be shared for one to answer the other.
_FITS = 0.75


def _words(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", fold(text)))


#: Mail addresses, handles, and numbers of seven digits or more, spaced or not.
_PERSONAL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?<!\w)@\w+|\+?\d(?:[\s().-]?\d){6,}")


def _without(text: str, private: tuple[str, ...]) -> str:
    """*text* without what belongs to the one person who asked."""
    for name in sorted((item.strip() for item in private), key=len, reverse=True):
        if name:
            text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "", text, flags=re.IGNORECASE)
    return " ".join(_PERSONAL.sub("", text).split())


class ApprovedAnswerService:
    """Proposes, approves, matches and withdraws approved answers."""

    def __init__(self, store: KnowledgeStorePort, index: KnowledgeIndexPort) -> None:
        self._store = store
        self._index = index

    async def propose(self, ctx: Context, questions: tuple[str, ...], answer: Bilingual) -> ApprovedAnswerId:
        """Add an answer as a draft for approval."""
        asked = {fold(q): q.strip() for q in questions if fold(q)}
        if not asked:
            raise RefusedBeforeEffect("Write the question. اكتب السؤال.", reason="no_question")
        return await self._store.save_approved_answer(ctx, ApprovedAnswer(
            id=ApprovedAnswerId(uuid4()), questions=tuple(asked.values()), answer=answer,
            state=AnswerState.DRAFT))

    async def offer_correction(
        self, ctx: Context, question: str, answer: Bilingual, private: tuple[str, ...] = (),
    ) -> ApprovedAnswerId:
        """A member's corrected reply as a draft answer. Approving it stays a separate step.

        Mail addresses, handles, long numbers and the words in *private* (the
        person's names) are taken out of the question and of both answers. A
        name not given here stays: the member reads the draft before approving.
        """
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise RefusedBeforeEffect(
                "A person decides what becomes an answer. يقرر شخص ما يصبح إجابة.",
                reason="not_a_person")
        clean = Bilingual(_without(answer.en, private), _without(answer.ar, private))
        return await self.propose(ctx, (_without(question, private),), clean)

    async def approve(self, ctx: Context, answer_id: ApprovedAnswerId, by: MemberId) -> None:
        """Approve an answer; it becomes searchable and quotable."""
        if ctx.actor.kind is not ActorKind.MEMBER or by != ctx.actor.id:
            raise RefusedBeforeEffect(
                "A member approves in their own name only. يعتمد العضو باسمه فقط.", reason="not_yourself")
        found = await self._answer(ctx, answer_id)
        if found.state is not AnswerState.DRAFT:
            raise RefusedBeforeEffect("Only a draft is approved. تُعتمد المسودة فقط.", reason="not_a_draft")
        await self._store.save_approved_answer(ctx, replace(
            found, state=AnswerState.APPROVED, approved_by=by, approved_at=datetime.now(timezone.utc)))

    async def withdraw(self, ctx: Context, answer_id: ApprovedAnswerId) -> None:
        """Withdraw an answer; it leaves search at once."""
        found = await self._answer(ctx, answer_id)
        await self._store.save_approved_answer(ctx, replace(found, state=AnswerState.RETIRED))

    async def match(self, ctx: Context, question: str, language: str | None) -> ApprovedAnswer | None:
        """The approved answer for *question*, when one fits well enough."""
        asked = _words(question)
        if not asked:
            return None
        # The index applies the workspace, audience, archive and expiry rules.
        hits = await self._index.search_index(ctx, IndexQuery(
            text=question, folded_terms=tuple(sorted(asked)), vector=None,
            kinds=frozenset({IndexedKind.APPROVED_ANSWER})))
        best, score = None, 0.0
        for hit in hits:
            found = await self._answer(ctx, ApprovedAnswerId(hit.id))
            for known in map(_words, found.questions):
                shared = len(asked & known) / len(asked | known) if known else 0.0
                if shared >= _FITS and shared > score:
                    best, score = found, shared
        return best

    async def from_approved_reply(
        self, ctx: Context, question: str, reply: str, language: str
    ) -> ApprovedAnswerId:
        """Propose a reply a person approved on X as a library answer."""
        not_wired("knowledge.answers.from_approved_reply")

    async def _answer(self, ctx: Context, answer_id: ApprovedAnswerId) -> ApprovedAnswer:
        cursor = None
        while True:
            page = await self._store.approved_answers(ctx, None, PageRequest(limit=200, cursor=cursor))
            for found in page.items:
                if found.id == answer_id:
                    return found
            cursor = page.next_cursor
            if not cursor:
                raise RefusedBeforeEffect("The answer is not there. الإجابة غير موجودة.", reason="not_found")
