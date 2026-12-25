"""A member's submitted reply: sent by flows, not before its time. And a post the agent drafts.

Fakes only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, PolicyRefused
from kazsocial.modules.conversations.ports import DraftBrief
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.storage.ports import NotYet
from test_start import run

TENANT, MEMBER, ACCOUNT, WORKSPACE = uuid4(), uuid4(), uuid4(), uuid4()
CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")


def now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, send_at=None, due=None) -> None:
        self.times, self.reached = (send_at, due), []

    async def send_time(self, ctx, run_id):
        return self.times

    async def mark_due(self, ctx, run_id):
        self.reached.append(run_id)


def gate(send_at, *, due=None, expired=False, decided=None):
    store = Store(send_at, due)
    flow = FlowService.__new__(FlowService)
    flow._store = store

    async def sql_true(ctx, sql, args):
        return expired

    async def decided_at(ctx, request_id):
        return decided

    flow._sql_true, flow._decided_at = sql_true, decided_at
    run(flow._wait_for_time(CTX, SimpleNamespace(id=uuid4()), uuid4()))
    return store


def test_nothing_leaves_before_its_time() -> None:
    with pytest.raises(NotYet) as held:
        gate(now() + timedelta(days=1))
    assert held.value.not_before <= now() + timedelta(seconds=61)


def test_a_run_without_a_time_is_not_held() -> None:
    assert gate(None).reached == []


def test_at_its_time_it_goes_on_and_the_time_is_marked_reached() -> None:
    assert len(gate(now() - timedelta(minutes=5)).reached) == 1


def test_more_than_an_hour_late_is_not_sent() -> None:
    with pytest.raises(PolicyRefused) as refused:
        gate(now() - timedelta(hours=2))
    assert refused.value.policy_id == "flows.late"


def test_an_approval_given_after_the_time_is_not_late() -> None:
    assert gate(now() - timedelta(hours=5), decided=now()).reached


def test_a_hold_after_the_time_was_reached_is_not_late() -> None:
    assert gate(now() - timedelta(hours=5), due=now() - timedelta(hours=4)).reached == []


def test_an_expired_approval_does_not_send() -> None:
    with pytest.raises(PolicyRefused) as refused:
        gate(now() - timedelta(minutes=5), expired=True)
    assert refused.value.policy_id == "flows.expired"


class Posting:
    """The parts ``draft_from_brief`` asks."""

    def __init__(self, may: bool) -> None:
        self.may, self.stored, self.asked = may, [], []
        self.config = {"database": self}

    async def transaction(self, ctx, work):
        return await work(self)

    async def fetch_value(self, sql, params=()):
        return self.may

    async def get_account(self, ctx, account_id):
        return SimpleNamespace(id=ACCOUNT, workspace_id=WORKSPACE, closed=False)

    async def draft_post(self, ctx, request):
        self.asked.append(request)
        return SimpleNamespace(text="made up post", language="en", needs_human=False)

    async def create_draft(self, ctx, draft, first):
        self.stored.append((draft, first))
        return draft.id


def brief(world: Posting, ctx: Context = CTX):
    flow = FlowService.__new__(FlowService)
    flow._store = flow._conversations = flow._drafting = world

    async def active(ctx):
        return None

    flow._require_active = active
    return run(flow.draft_from_brief(ctx, ACCOUNT, DraftBrief(topic="opening hours")))


def test_the_agent_writes_a_draft_of_the_member_and_sends_nothing() -> None:
    world = Posting(may=True)
    brief(world)
    draft, first = world.stored[0]
    assert draft.created_by == MEMBER and draft.action == "conversations.publish"
    assert draft.in_reply_to is None and first.by_agent
    assert "opening hours" in world.asked[0].instructions


def test_without_the_right_the_agent_is_not_asked() -> None:
    world = Posting(may=False)
    with pytest.raises(NotPermitted):
        brief(world)
    assert world.asked == [] and world.stored == []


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
