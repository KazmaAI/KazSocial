"""A draft the agent marked for a person never leaves without one, and no message is lost.

No database and no network: the governor and the flow service run over small fakes.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import MAX_DEFER_S
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.modules.channels.services import desk
from kazsocial.modules.conversations.ports import DraftVersion
from kazsocial.modules.flows.ports import FlowRunStatus
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.ports import CheckStep, Outcome, ProposedAction
from kazsocial.modules.governor.services import decide
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.storage.ports import CouldNotTell

SOURCE = Path(__file__).resolve().parents[1] / "src" / "kazsocial"


def run(work):
    return asyncio.run(work)


def _ctx() -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(kind=ActorKind.SYSTEM, id="test"), trace_id="t")


def _version(draft_id, *, marked: bool, number: int = 1) -> DraftVersion:
    return DraftVersion(
        id=uuid4(), draft_id=draft_id, number=number, text="made up words", language="en",
        written_at=datetime.now(timezone.utc), needs_person=marked,
        person_reason="The draft was not checked | لم تُفحص المسودة" if marked else "",
    )


def _proposed(draft_id, version: int = 1) -> ProposedAction:
    return ProposedAction(
        action="conversations.reply", account_id=uuid4(), interaction_id=uuid4(),
        text="made up words", draft_id=draft_id, draft_version=version)


# -- the governor reads the stored mark ----------------------------------------

def _governor(monkeypatch, versions, *, voted: bool = False, unvoted_request=None,
              authorised=None):
    """A governor whose other steps pass. A person's request exists when *voted*."""
    monkeypatch.setattr(decide, "require_action", lambda *args: None)
    monkeypatch.setattr(decide, "action_visibility", lambda *args: "public")

    class _People:
        async def versions(self, ctx, draft_id):
            if isinstance(versions, Exception):
                raise versions
            return versions

    class _Decisions:
        async def record(self, ctx, decision):
            return None

        async def get(self, ctx, decision_id):
            return SimpleNamespace(approval_request_id=authorised)

    governor = Governor(None, None, None, None, None, _People(), None, None, None, None)
    governor._decisions = _Decisions()

    async def passes(*args, **kwargs):
        return None

    for name in ("check_stop_all", "check_network_floors", "check_circuit", "check_feature",
                 "check_quota", "check_subject", "check_moderation"):
        setattr(governor, name, passes)

    async def setting(ctx, key):
        return "none"

    async def value(ctx, sql, args):
        return "public"

    async def permitting(ctx, proposed, policy_id=None, person_required=False):
        if voted:
            return uuid4()
        return None if person_required else unvoted_request

    async def permits(ctx, request_id):
        return True

    async def approved_by_a_person(ctx, request_id):
        return voted

    governor._setting, governor._value = setting, value
    governor._permitting_request = permitting
    governor._request_permits = permits
    governor._a_person_approved = approved_by_a_person
    return governor


def test_a_marked_version_is_asked_though_the_organisation_needs_no_approval(monkeypatch):
    draft = uuid4()
    governor = _governor(monkeypatch, (_version(draft, marked=True),))
    decision = run(governor.decide(_ctx(), _proposed(draft)))
    assert decision.outcome is Outcome.ASK and decision.step is CheckStep.APPROVAL
    assert not decision.unread


def test_a_request_nobody_voted_on_does_not_permit_a_marked_version(monkeypatch):
    draft = uuid4()
    governor = _governor(monkeypatch, (_version(draft, marked=True),), unvoted_request=uuid4())
    decision = run(governor.decide(_ctx(), _proposed(draft), requires_approval=True))
    assert decision.outcome is Outcome.ASK


def test_a_persons_approval_of_this_version_ends_the_mark(monkeypatch):
    draft = uuid4()
    governor = _governor(monkeypatch, (_version(draft, marked=True),), voted=True)
    decision = run(governor.decide(_ctx(), _proposed(draft)))
    assert decision.outcome is Outcome.ALLOW and decision.approval_request_id is not None


def test_a_version_a_person_wrote_is_not_marked(monkeypatch):
    draft = uuid4()
    versions = (_version(draft, marked=True), _version(draft, marked=False, number=2))
    governor = _governor(monkeypatch, versions)
    decision = run(governor.decide(_ctx(), _proposed(draft, version=2)))
    assert decision.outcome is Outcome.ALLOW


@pytest.mark.parametrize("versions", [RuntimeError("down"), ()])
def test_a_mark_that_cannot_be_read_permits_nothing_and_ends_nothing(monkeypatch, versions):
    draft = uuid4()
    governor = _governor(monkeypatch, versions)
    decision = run(governor.decide(_ctx(), _proposed(draft)))
    assert decision.outcome is not Outcome.ALLOW and decision.unread


@pytest.mark.parametrize("request_id, voted, stopped", [
    (None, False, True), ("unvoted", False, True), ("voted", True, False),
])
def test_the_recheck_at_the_handoff_reads_the_mark(monkeypatch, request_id, voted, stopped):
    draft = uuid4()
    request = None if request_id is None else uuid4()
    governor = _governor(
        monkeypatch, (_version(draft, marked=True),), voted=voted, authorised=request)
    found = run(governor.recheck(_ctx(), _proposed(draft), None, uuid4()))
    assert (found is not None) is stopped


def test_the_final_question_before_a_send_knows_the_mark():
    text = (SOURCE / "modules/flows/migrations/0021_person_mark.sql").read_text("utf-8")
    assert "kazsocial_version_needs_person(p_tenant, p_draft, p_version)" in text
    assert "kazsocial_person_approved(" in text and "'needs_person'" in text


def test_the_mark_is_stored_on_the_version_and_never_taken_off():
    text = (SOURCE / "modules/conversations/migrations/0060_needs_person.sql").read_text("utf-8")
    assert "add column needs_person boolean not null default false" in text
    assert "NEW.needs_person := NEW.needs_person or OLD.needs_person" in text
    assert "NEW.person_reason := ''" in text
    store = (SOURCE / "modules/conversations/adapters/store_sql.py").read_text("utf-8")
    assert store.count("needs_person") >= 3


def test_the_card_and_the_web_reading_say_why_in_the_readers_language():
    version = _version(uuid4(), marked=True)
    assert "The draft was not checked" in desk.card_words(version, "en")
    assert "لم تُفحص المسودة" in desk.card_words(version, "ar")
    assert desk.card_words(_version(uuid4(), marked=False), "en") == "made up words"
    page = (SOURCE / "ui/web/pages/approvals.js").read_text("utf-8")
    assert "needs_person" in page and "person_reason" in page


# -- what flows asks the agent, and what it does when no draft comes -----------

def _interaction(**over):
    values = dict(
        id=uuid4(), account_id=uuid4(), person_id=uuid4(), conversation_id=uuid4(),
        text="a made up question", language="en", external_id="m-2", unreadable=False,
        network="made-up", in_reply_to_external_id=None,
        visibility="public", occurred_at=datetime.now(timezone.utc))
    values.update(over)
    return SimpleNamespace(**values)


class _Conversations:
    def __init__(self, items=(), workspace=None):
        self.items = items
        self.workspace = workspace
        self.drafts: dict = {}

    async def get_account(self, ctx, account_id):
        return SimpleNamespace(workspace_id=self.workspace)

    async def interactions(self, ctx, account_id, page, kinds):
        return SimpleNamespace(items=self.items)

    async def versions(self, ctx, draft_id):
        return (SimpleNamespace(text=self.drafts[draft_id]),)


class _Store:
    def __init__(self, since=None, runs=()):
        self.since = since
        self.runs = runs

    async def held_since(self, ctx, interaction_id, until=None):
        return self.since or until

    async def runs_for_interaction(self, ctx, interaction_id):
        return [run for run in self.runs if run.interaction_id == interaction_id]


class _Drafting:
    def __init__(self, fails=None):
        self.fails = fails
        self.seen = None

    async def draft_reply(self, ctx, request):
        self.seen = (ctx, request)
        if self.fails is not None:
            raise self.fails
        return "drafted"


def _flows(drafting, conversations=None, store=None):
    flows = FlowService.__new__(FlowService)
    flows._drafting = drafting
    flows._conversations = conversations or _Conversations()
    flows._store = store or _Store()
    flows._adapters = flows._network = None
    return flows


_FLOW = SimpleNamespace(trigger_id="flows.interaction")


def test_the_request_names_the_person_the_conversation_and_the_workspace():
    interaction = _interaction()
    earlier = _interaction(
        conversation_id=interaction.conversation_id, text="we asked before", external_id="m-1",
        occurred_at=interaction.occurred_at - timedelta(minutes=5))
    other = _interaction(text="another thread", occurred_at=earlier.occurred_at)
    draft = uuid4()
    answered = SimpleNamespace(
        interaction_id=earlier.id, status=FlowRunStatus.DONE, action_id="flows.answer",
        draft_id=draft)
    workspace = uuid4()
    conversations = _Conversations((interaction, other, earlier), workspace)
    conversations.drafts[draft] = "what we answered"
    drafting = _Drafting()
    flows = _flows(drafting, conversations, _Store(runs=(answered,)))

    assert run(flows._ask_agent(_ctx(), interaction, _FLOW)) == "drafted"
    ctx, request = drafting.seen
    assert ctx.workspace_id == workspace
    assert request.person_id == interaction.person_id
    assert request.conversation_id == interaction.conversation_id
    assert [item.text for item in request.outside] == ["a made up question"]
    assert [item.text for item in request.history] == ["we asked before", "what we answered"]


def test_a_refusal_by_the_agent_is_left_as_a_refusal():
    refused = PolicyRefused("No. لا.", policy_id="agent.fence.audit")
    with pytest.raises(PolicyRefused) as found:
        run(_flows(_Drafting(refused))._ask_agent(_ctx(), _interaction(), _FLOW))
    assert found.value is refused


@pytest.mark.parametrize("fails", [CouldNotTell("the model"), RuntimeError("bug")])
def test_no_draft_keeps_the_work_for_later(fails):
    with pytest.raises(CouldNotTell):
        run(_flows(_Drafting(fails))._ask_agent(_ctx(), _interaction(), _FLOW))


@pytest.mark.parametrize("fails", [CouldNotTell("the model"), RuntimeError("bug")])
def test_after_a_day_without_a_draft_a_person_is_told(fails):
    since = datetime.now(timezone.utc) - timedelta(seconds=MAX_DEFER_S + 60)
    with pytest.raises(PolicyRefused) as found:
        run(_flows(_Drafting(fails), store=_Store(since))._ask_agent(
            _ctx(), _interaction(), _FLOW))
    assert found.value.policy_id == "flows.agent"


def test_another_answer_of_the_product_is_told_at_once_without_the_persons_words():
    with pytest.raises(PolicyRefused) as found:
        run(_flows(_Drafting(ConfigError("No model. لا نموذج.")))._ask_agent(
            _ctx(), _interaction(), _FLOW))
    assert found.value.policy_id == "flows.agent"
    assert "made up" not in found.value.safe_message
