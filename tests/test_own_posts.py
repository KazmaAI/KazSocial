"""A member's submitted reply goes by the flows' own send path, and its card says who wrote it.

Fakes only.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.channels.services.desk import card_words
from kazsocial.modules.conversations.ports import ProposedAction
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.services.decide import _approval_args
from test_start import run

TENANT, MEMBER = uuid4(), uuid4()
CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")


def test_a_draft_that_answers_nothing_and_is_no_post_is_refused() -> None:
    class Conversations:
        async def get_draft(self, ctx, draft_id):
            return SimpleNamespace(id=draft_id, in_reply_to=None, action="conversations.reply")

    flow = FlowService.__new__(FlowService)
    flow._conversations = Conversations()

    async def active(ctx):
        return None

    flow._require_active = active
    with pytest.raises(PolicyRefused) as refused:
        run(flow.submit_reply(CTX, uuid4()))
    assert refused.value.policy_id == "flows.post"


def test_an_approval_of_a_post_is_bound_to_its_draft_and_version() -> None:
    draft = uuid4()
    proposed = ProposedAction(
        action="conversations.publish", account_id=uuid4(), interaction_id=None,
        text="made up", draft_id=draft, draft_version=3,
    )
    args = _approval_args(proposed, "digest")
    assert args[:4] == (draft, draft, 3, "digest")


def test_the_card_of_a_new_post_says_it_is_one() -> None:
    version = SimpleNamespace(text="made up post", needs_person=False)
    english = card_words(version, Locale.EN, "Sam Example", new_post=True)
    arabic = card_words(version, Locale.AR, "Sam Example", new_post=True)
    assert english == "made up post\n\nA new public post\nWritten by Sam Example"
    assert arabic == "made up post\n\nمنشور عام جديد\nبقلم Sam Example"


def test_the_card_says_who_wrote_the_words() -> None:
    version = SimpleNamespace(text="made up reply", needs_person=False)
    assert card_words(version, Locale.EN, "Sam Example") == "made up reply\n\nWritten by Sam Example"
    assert card_words(version, Locale.AR, "Sam Example") == "made up reply\n\nبقلم Sam Example"
    # The agent's draft keeps its card as it was.
    assert card_words(version, Locale.EN) == "made up reply"
