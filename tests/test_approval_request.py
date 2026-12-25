"""A member asks approval for a draft: their right, and the flow's own request. Fakes only."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, PolicyRefused
from kazsocial.modules.governor.ports import RiskLevel
from kazsocial.modules.governor.services.service import ApprovalService
from test_start import run

TENANT, MEMBER, ACCOUNT, WORKSPACE = uuid4(), uuid4(), uuid4(), uuid4()
CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")
NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)


class Database:
    def __init__(self, *rights: str, visibility: str = "public") -> None:
        self.rights, self.visibility, self.ran = set(rights), visibility, []

    async def transaction(self, ctx, work):
        return await work(self)

    async def fetch_value(self, sql, params=()):
        self.ran.append((sql, params))
        if "kazsocial_member_may" in sql:
            return params[2] in self.rights
        if "kazsocial_action_visibility" in sql:
            return self.visibility
        return None

    async def fetch_one(self, sql, params=()):
        self.ran.append((sql, params))
        if "kazsocial_resolve_approval_policy" in sql:
            return {"id": None, "required_approvals": 1, "expires_after_s": 60}
        if "insert into approval_requests" in sql:
            return {"id": params[0]}
        if "from approval_requests r" in sql:
            return {
                "id": params[1], "action": "conversations.reply", "subject_type": "thread",
                "subject_id": uuid4(), "summary": "", "status": "pending", "created_at": NOW,
                "policy_id": None, "workspace_id": WORKSPACE, "requested_by": MEMBER,
                "expires_at": NOW, "subject_digest": "", "draft_id": uuid4(),
                "draft_version": 1, "account": ACCOUNT,
            }
        return None

    async def execute(self, sql, params=()):
        self.ran.append((sql, params))
        return 1

    def said(self, piece: str) -> list:
        return [params for sql, params in self.ran if piece in sql]


class Drafts:
    def __init__(self, text: str = "made up") -> None:
        self.text = text
        self.draft = SimpleNamespace(
            id=uuid4(), account_id=ACCOUNT, action="conversations.reply", current_version=1,
            state="drafting", in_reply_to=uuid4(),
        )

    async def get_draft(self, ctx, draft_id):
        return self.draft

    async def versions(self, ctx, draft_id):
        return (SimpleNamespace(number=1, text=self.text),)

    async def get_account(self, ctx, account_id):
        return SimpleNamespace(workspace_id=WORKSPACE)

    async def get_interaction(self, ctx, interaction_id):
        return SimpleNamespace(person_id=None, deleted_on_network_at=None)


def ask(database, drafts, ctx=CTX):
    service = ApprovalService(None, None, None, {}, database=database, drafts=drafts)
    return run(service.request(
        ctx, "conversations.reply", "draft", drafts.draft.id, "", RiskLevel.HIGH, ACCOUNT,
    ))


def test_a_member_without_the_right_opens_nothing() -> None:
    database = Database()
    with pytest.raises(NotPermitted):
        ask(database, Drafts())
    assert not database.said("insert into approval_requests")


def test_the_agent_does_not_ask_through_this_door() -> None:
    with pytest.raises(PolicyRefused):
        ask(Database("draft.edit"), Drafts(), Context(TENANT, Actor(ActorKind.SYSTEM, uuid4()), "t"))


def test_a_private_draft_needs_the_private_right() -> None:
    with pytest.raises(NotPermitted):
        ask(Database("draft.edit", visibility="private"), Drafts())


def test_the_request_is_the_flows_own_bound_to_the_message_and_the_member() -> None:
    database, drafts = Database("draft.edit"), Drafts()
    ask(database, drafts)
    params = database.said("insert into approval_requests")[0]
    assert drafts.draft.in_reply_to in params and MEMBER in params and "member" in params
    assert database.said("kazsocial_resolve_approval_policy")


def test_erased_words_are_not_asked_about() -> None:
    database = Database("draft.edit")
    with pytest.raises(PolicyRefused):
        ask(database, Drafts(text=""))
    assert not database.said("insert into approval_requests")


def test_why_a_person_is_asked_is_the_governors_own_reason_in_both_languages() -> None:
    from kazsocial.modules.governor.services.service import _why

    asked: list = []

    class Session:
        async def fetch_one(self, sql, params=()):
            asked.append((sql, params))
            return {"reason_en": "A made-up reason.", "reason_ar": "سبب مختلق."}

    tenant, draft = uuid4(), uuid4()
    context = Context(tenant, Actor(ActorKind.MEMBER, uuid4()), "test-trace")
    found = run(_why(Session(), context, draft, 2))
    assert (found.en, found.ar) == ("A made-up reason.", "سبب مختلق.")
    sql, params = asked[0]
    assert "outcome = 'ask'" in sql and "order by (step = 'approval')" in sql
    assert params == (tenant, draft, 2)
