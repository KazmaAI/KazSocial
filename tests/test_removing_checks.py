"""Removing a word list or a check policy asks the right and reaches the store: fakes only."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from kazsocial.modules.moderation.services.blocklists import BlocklistService
from kazsocial.modules.moderation.services.policies import ModerationPolicyService
from test_start import run


def test_each_removal_needs_the_right_and_reaches_the_store() -> None:
    done: list = []

    class Store:
        async def delete_blocklist(self, ctx, list_id):
            done.append(("list", list_id))

        async def delete_policy(self, ctx, policy_id):
            done.append(("policy", policy_id))

    ctx = SimpleNamespace(require=lambda permission: done.append(permission))
    one, two = uuid4(), uuid4()

    async def scenario() -> None:
        await BlocklistService(Store()).delete_list(ctx, one)
        await ModerationPolicyService(Store()).delete_policy(ctx, two)

    run(scenario())
    assert done == ["moderation.manage", ("list", one), "moderation.manage", ("policy", two)]
