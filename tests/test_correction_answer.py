"""A corrected reply offered as an approved answer: a draft, without the person's details."""

from __future__ import annotations

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.knowledge.ports import AnswerState
from kazsocial.modules.knowledge.services.answers import ApprovedAnswerService
from test_agent_flow import _ctx, _go


class _Store:
    def __init__(self) -> None:
        self.saved = []

    async def save_approved_answer(self, ctx, answer):
        self.saved.append(answer)
        return answer.id


def _offer(ctx, store, private=()):
    service = ApprovedAnswerService(store, None)
    return _go(service.offer_correction(
        ctx, "@harbour_desk I am Sami Example, when do you open? sami@made-up.example",
        Bilingual("Dear Sami Example, we open at nine. Call +965 5000 0000.",
                  "نفتح الساعة التاسعة. ٥٠٠٠٠٠٠٠"),
        private))


def test_it_is_proposed_as_a_draft_without_the_persons_details() -> None:
    store = _Store()
    _offer(_ctx(), store, ("Sami Example",))
    (answer,) = store.saved
    said = " ".join((*answer.questions, answer.answer.en, answer.answer.ar))
    assert answer.state is AnswerState.DRAFT and answer.approved_by is None
    for detail in ("Sami", "made-up.example", "@harbour_desk", "5000", "٥٠٠٠"):
        assert detail not in said
    assert "we open at nine" in answer.answer.en


def test_only_a_member_may_offer_one() -> None:
    ctx = _ctx()
    system = Context(
        tenant_id=ctx.tenant_id, actor=Actor(ActorKind.SYSTEM, ctx.actor.id), trace_id="t")
    store = _Store()
    with pytest.raises(RefusedBeforeEffect):
        _offer(system, store)
    assert not store.saved
