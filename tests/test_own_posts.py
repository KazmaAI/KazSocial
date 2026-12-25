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
from kazsocial.modules.flows.services.loop import FlowService
from test_start import run

TENANT, MEMBER = uuid4(), uuid4()
CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")


def test_a_new_post_is_not_queued_for_a_send_that_does_not_exist() -> None:
    class Conversations:
        async def get_draft(self, ctx, draft_id):
            return SimpleNamespace(id=draft_id, in_reply_to=None)

    flow = FlowService.__new__(FlowService)
    flow._conversations = Conversations()

    async def active(ctx):
        return None

    flow._require_active = active
    with pytest.raises(PolicyRefused) as refused:
        run(flow.submit_reply(CTX, uuid4()))
    assert refused.value.policy_id == "flows.post"


def test_the_card_says_who_wrote_the_words() -> None:
    version = SimpleNamespace(text="made up reply", needs_person=False)
    assert card_words(version, Locale.EN, "Sam Example") == "made up reply\n\nWritten by Sam Example"
    assert card_words(version, Locale.AR, "Sam Example") == "made up reply\n\nبقلم Sam Example"
    # The agent's draft keeps its card as it was.
    assert card_words(version, Locale.EN) == "made up reply"
