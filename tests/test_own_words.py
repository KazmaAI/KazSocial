"""One member who alone may approve confirms their own words, on the web."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.governor.ports import DecisionKind, DecisionSurface
from kazsocial.modules.governor.services.service import ApprovalService

run = asyncio.run
WORDS = "A made-up reply"


def _asked(others: str | None):
    """A request the member wrote themselves. *others*: why they may not confirm it."""
    member, inserted = uuid4(), []
    row = {
        "id": uuid4(), "action": "conversations.reply", "subject_type": "draft",
        "subject_id": uuid4(), "summary": "", "status": "pending",
        "created_at": datetime.now(timezone.utc), "policy_id": None, "workspace_id": uuid4(),
        "requested_by": member, "expires_at": None, "subject_digest": "", "draft_id": uuid4(),
        "draft_version": 1, "account": uuid4(),
    }

    class _Session:
        async def fetch_one(self, sql, values):
            return row

        async def fetch_value(self, sql, values):
            if "kazsocial_approval_refusal" in sql:
                return "the member may not approve their own request"
            if "kazsocial_own_words_block" in sql:
                return others
            return 1

        async def execute(self, sql, values):
            inserted.append(values)

    class _Database:
        async def transaction(self, ctx, work):
            return await work(_Session())

    class _Drafts:
        async def versions(self, ctx, draft_id):
            return (SimpleNamespace(number=1, text=WORDS),)

    ctx = Context(tenant_id=uuid4(), actor=Actor(ActorKind.MEMBER, member), trace_id="t")
    service = ApprovalService(None, None, None, {}, database=_Database(), drafts=_Drafts())

    def decide(**given):
        return run(service.decide(
            ctx, row["id"], DecisionKind.APPROVE, DecisionSurface.WEB, seen_version=1, **given))

    return decide, inserted


def test_their_own_words_need_a_second_confirmation() -> None:
    decide, inserted = _asked(None)
    with pytest.raises(PolicyRefused) as refused:
        decide()
    assert refused.value.policy_id == "approval.own_words" and not inserted


def test_the_confirmation_names_the_exact_words() -> None:
    decide, inserted = _asked(None)
    with pytest.raises(PolicyRefused) as refused:
        decide(own_words=WORDS + ".")
    assert refused.value.policy_id == "approval.version" and not inserted
    decide(own_words=WORDS)
    [values] = inserted
    assert values[-1] is True


def test_with_a_second_approver_it_is_refused_as_before() -> None:
    decide, inserted = _asked("another member may approve")
    with pytest.raises(PolicyRefused) as refused:
        decide(own_words=WORDS)
    assert refused.value.policy_id == "approval.member" and not inserted
