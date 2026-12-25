"""A member's submitted reply goes by the flows' own send path, and its card says who wrote it.

Fakes only.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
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
