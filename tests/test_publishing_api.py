"""The routes of a member's own posts: asked of the agent, timed, deleted, listed.

Fakes only; the handlers are called straight.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.api.handlers import HANDLERS
from kazsocial.api.http import ApiError
from kazsocial.api.routes import ROUTES
from kazsocial.modules.conversations.ports import DraftState
from kazsocial.modules.flows.ports import ApprovalPending
from test_start import run

MINE = (
    ("POST", "/v1/drafts/from-brief"),
    ("POST", "/v1/drafts/{id}/schedule"),
    ("POST", "/v1/drafts/{id}/unschedule"),
    ("POST", "/v1/publications/{id}/delete-on-x"),
    ("GET", "/v1/publications"),
    ("GET", "/v1/publications/{id}"),
    ("GET", "/v1/schedules/calendar"),
)


def test_each_is_a_route_with_a_handler_of_this_file() -> None:
    routes = {(r.method.value, r.path) for r in ROUTES}
    for key in MINE:
        assert key in routes and HANDLERS[key].run.__module__ == "kazsocial.api.publishing", key


def test_a_time_and_a_deletion_need_the_version_read() -> None:
    for key in MINE[1:4]:
        assert HANDLERS[key].version is not None, key


def test_a_delete_that_waits_says_so() -> None:
    request = uuid4()

    class Flows:
        async def delete_post(self, ctx, publication_id):
            return ApprovalPending(request)

    r = SimpleNamespace(ctx=None, id=lambda name="id": uuid4(), route=None)
    found = run(HANDLERS[MINE[3]].run(SimpleNamespace(flows=Flows()), r))
    assert json.loads(found.body) == {"outcome": "waits", "approval_request_id": str(request)}


@pytest.mark.parametrize("state, asked", [(DraftState.DRAFTING, "submit"),
                                          (DraftState.SUBMITTED, "schedule")])
def test_a_time_submits_a_new_draft_and_moves_a_submitted_one(state, asked) -> None:
    called = []

    class Drafts:
        async def get(self, ctx, draft_id):
            return SimpleNamespace(state=state, current_version=1)

        async def submit(self, ctx, draft_id, at):
            called.append("submit")
            return uuid4()

        async def schedule(self, ctx, draft_id, at):
            called.append("schedule")

    async def may(*args):
        return True

    r = SimpleNamespace(
        ctx=SimpleNamespace(actor=SimpleNamespace(id=uuid4())), id=lambda name="id": uuid4(),
        text=lambda name, limit, **more: "2099-01-01T10:00:00+03:00", route=None,
    )
    deps = SimpleNamespace(drafts=Drafts(), may=may)
    run(HANDLERS[MINE[1]].run(deps, r))
    assert called == [asked]


def test_a_time_without_a_zone_is_refused() -> None:
    r = SimpleNamespace(text=lambda name, limit, **more: "2099-01-01T10:00:00", id=uuid4)
    with pytest.raises(ApiError):
        run(HANDLERS[MINE[1]].run(SimpleNamespace(drafts=object()), r))
