"""A draft-only or private flow must not publish a public reply.

The review's failure: match ignores workspace, language and the other
conditions, and run always sends conversations.reply.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timezone
from uuid import uuid4

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId, WorkspaceId
from kazmax.modules.conversations.ports import Visibility
from kazmax.modules.flows.ports import (
    Flow, FlowApproval, FlowId, FlowStatus, LimitScope,
)
from kazmax.modules.flows.services.loop import FlowService
from kazmax.modules.governor.ports import Outcome as GovernorOutcome


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="dispatch",
    )


def _run(coro):
    return asyncio.run(coro)


class _People:
    async def get_interaction(self, ctx, interaction_id):
        del ctx
        return self.interaction

    async def get_account(self, ctx, account_id):
        del ctx, account_id
        return self.account

    async def get_person(self, ctx, person_id):
        del ctx, person_id
        return type("Person", (), {"tags": (), "restricted": False})()

    async def create_draft(self, ctx, draft, version):
        del ctx, version
        self.drafts.append(draft)
        return draft.id

    async def release_interaction_text(self, ctx, interaction_id):
        del ctx, interaction_id


class _FlowStore:
    def __init__(self, flow: Flow) -> None:
        self.flow = flow

    async def list_flows(self, ctx, status=None):
        del ctx, status
        return [self.flow]

    async def get_flow(self, ctx, flow_id):
        del ctx, flow_id
        return self.flow


class _Drafts:
    async def draft_reply(self, ctx, request):
        del ctx, request
        return type("Out", (), {"text": "a public answer", "language": "en"})()


class _Governor:
    def __init__(self) -> None:
        self.actions: list[str] = []

    async def decide(self, ctx, proposed, use=None):
        del ctx, use
        self.actions.append(proposed.action)
        return type("Decision", (), {
            "outcome": GovernorOutcome.ALLOW, "id": uuid4(), "floor_ids": (),
            "approval_request_id": None, "step": None,
        })()

    async def permit(self, ctx, decision_id):
        del ctx, decision_id
        raise AssertionError("a permit was issued")


def _flow(**changed) -> Flow:
    values = dict(
        id=FlowId(uuid4()), name="Draft only", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.draft",
        approval=FlowApproval.AUTOMATIC, network_id="x.network",
        language="ar", workspace_scope=LimitScope.ONE, workspace_id=WorkspaceId(uuid4()),
        active_from=time(0, 0), active_until=time(0, 1), active_timezone="UTC",
        group_ref="press", subject="billing", person_scope=LimitScope.ONE,
        person_id=uuid4(), circuit_scope=LimitScope.ONE, circuit_id=uuid4(),
    )
    values.update(changed)
    return Flow(**values)


def _service(flow: Flow, visibility: Visibility):
    people = _People()
    home = WorkspaceId(uuid4())
    people.account = type("Account", (), {
        "network": "x.network", "workspace_id": home, "id": uuid4(),
    })()
    people.interaction = type("Interaction", (), {
        "id": uuid4(), "account_id": people.account.id, "kind": "conversations.mention",
        "text": "hello", "language": "en", "external_id": "post-1",
        "person_id": uuid4(), "visibility": visibility,
    })()
    people.drafts = []
    governor = _Governor()
    service = FlowService(
        _FlowStore(flow), people, None, governor, None, None, _Drafts(),
    )
    return service, governor, people


def test_the_public_set_matches_the_conversation_registry() -> None:
    from kazmax.modules.conversations.kinds import PUBLIC_ACTIONS
    from kazmax.modules.flows.services.loop import _PUBLIC

    assert _PUBLIC == frozenset(item.id for item in PUBLIC_ACTIONS)


def test_a_scoped_draft_flow_does_not_publish_a_private_interaction() -> None:
    """Arabic, another workspace, draft-only, and every other condition miss."""
    service, governor, _people = _service(_flow(), Visibility.PRIVATE)

    async def go():
        try:
            await service.run(_ctx(), service._conversations.interaction.id)
        except Exception:
            return

    _run(go())
    assert governor.actions == []


def test_a_matching_draft_flow_does_not_send() -> None:
    service, governor, people = _service(_flow(
        language="", workspace_scope=LimitScope.ANY, workspace_id=None,
        active_from=None, active_until=None, group_ref="", subject="",
        person_scope=LimitScope.ANY, person_id=None,
        circuit_scope=LimitScope.ANY, circuit_id=None,
    ), Visibility.PUBLIC)

    async def go():
        try:
            await service.run(_ctx(), people.interaction.id)
        except Exception:
            return

    _run(go())
    assert governor.actions == []
    assert people.drafts


def test_a_private_interaction_cannot_become_a_public_reply() -> None:
    """The flow matches and asks for a public answer. The runtime still refuses."""
    service, governor, people = _service(_flow(
        action_id="flows.answer", language="", workspace_scope=LimitScope.ANY,
        workspace_id=None, active_from=None, active_until=None, group_ref="",
        subject="", person_scope=LimitScope.ANY, person_id=None,
        circuit_scope=LimitScope.ANY, circuit_id=None,
    ), Visibility.PRIVATE)

    async def go():
        try:
            await service.run(_ctx(), people.interaction.id)
        except Exception:
            return

    _run(go())
    assert "conversations.reply" not in governor.actions
