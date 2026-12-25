"""A member's own reply or post: sent by flows, not before its time. A post the agent drafts,
and one of our posts deleted.

Fakes only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.channels.services.desk import card_words
from kazsocial.modules.conversations.ports import DraftBrief, ProposedAction, PublicationState
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.services.decide import _approval_args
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


def deleting(state: PublicationState):
    async def get_publication(ctx, publication_id):
        return SimpleNamespace(
            id=publication_id, account_id=ACCOUNT, state=state, external_id="1000",
        )

    async def get_account(ctx, account_id):
        return SimpleNamespace(id=ACCOUNT, workspace_id=WORKSPACE, network="x")

    async def allowed(*args):
        return None

    flow = FlowService.__new__(FlowService)
    flow._conversations = SimpleNamespace(
        get_publication=get_publication, get_account=get_account,
    )
    flow._require_active = allowed
    flow._require_right = allowed
    return flow


@pytest.mark.parametrize("state, policy", [
    (PublicationState.DELETED, "flows.deleted"),
    (PublicationState.OUTCOME_UNKNOWN, "flows.post"),
])
def test_only_a_published_post_is_deleted(state, policy) -> None:
    with pytest.raises(PolicyRefused) as refused:
        run(deleting(state).delete_post(CTX, uuid4()))
    assert refused.value.policy_id == policy


def test_an_approval_of_a_deletion_is_about_that_publication() -> None:
    publication, draft = uuid4(), uuid4()
    proposed = ProposedAction(
        action="conversations.delete", account_id=uuid4(), text="made up", draft_id=draft,
        draft_version=1, subject_id=publication,
    )
    assert _approval_args(proposed, "digest")[:3] == (publication, draft, 1)


def test_the_card_of_a_deletion_says_so_in_both_languages() -> None:
    version = SimpleNamespace(text="made up post", needs_person=False)
    assert card_words(version, Locale.EN, delete=True) == "made up post\n\nDelete this post"
    assert card_words(version, Locale.AR, delete=True) == "made up post\n\nحذف هذا المنشور"
