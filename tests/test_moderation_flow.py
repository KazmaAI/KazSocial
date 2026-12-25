"""Moderation where it bites: the governor's step, the floors, the flagged event, rights and triage."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.ports import DraftVersion, ProposedAction, Visibility
from kazsocial.modules.flows.services.loop import CouldNotTell, FlowService
from kazsocial.modules.governor.ports import CheckStep, Outcome
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.moderation.adapters.pii import PatternPiiDetector
from kazsocial.modules.moderation.adapters.store import PostgresModerationStore
from kazsocial.modules.moderation.ports import (
    Blocklist,
    Check,
    CheckResult,
    CheckRule,
    ModerationAction,
    ModerationPolicy,
    ModerationRecord,
    ModerationStage,
    ModerationVerdict,
    Severity,
)
from kazsocial.modules.moderation.services.blocklists import BlocklistService
from kazsocial.modules.moderation.services.outgoing import DraftModeration
from kazsocial.modules.moderation.services.policies import ModerationPolicyService


def run(coroutine):
    return asyncio.run(coroutine)


def _ctx(*permissions: str) -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="flow",
        permissions=frozenset(permissions))


def _policy(action=ModerationAction.BLOCK, check=Check.TOXICITY) -> ModerationPolicy:
    return ModerationPolicy(uuid4(), ModerationStage.BEFORE_PUBLISH, (CheckRule(check, 0.5, action),))


class _Store:
    def __init__(self, policies=(), incoming=(), lists=()) -> None:
        self.rows, self.incoming, self.lists, self.records = policies, incoming, lists, []

    async def policies(self, ctx, stage):
        return tuple(self.rows)

    async def match_blocklists(self, ctx, folded_text, external_user_id, domains):
        return ()

    async def blocklists(self, ctx):
        return tuple(self.lists)

    async def record_result(self, ctx, record):
        self.records.append(record)
        return record.id

    async def results(self, ctx, subject_ref):
        if not subject_ref.startswith("network_post:"):
            return ()
        return tuple(
            ModerationRecord(uuid4(), ModerationStage.INCOMING, ModerationVerdict(action, ()),
                             datetime.now(timezone.utc), subject_ref)
            for action in self.incoming)


class _Classifier:
    """Answers every check asked: ``found`` True, False, or None for no answer."""

    option_id = "test.classifier"

    def __init__(self, found) -> None:
        self.found, self.calls = found, 0

    async def supported_checks(self, ctx):
        return frozenset(Check)

    async def classify(self, ctx, item, checks):
        self.calls += 1
        if self.found is None:
            return ()
        return tuple(
            CheckResult(check, 1.0 if self.found else 0.0,
                        Severity.HIGH if self.found else Severity.NONE, self.option_id)
            for check in checks)


class _People:
    def __init__(self, text="hello", extras=None, body="") -> None:
        self.version = DraftVersion(
            id=uuid4(), draft_id=uuid4(), number=1, text=text, language="en",
            written_at=datetime.now(timezone.utc), extras=extras or {})
        self.body = body

    async def versions(self, ctx, draft_id):
        return (self.version,)

    async def get_template(self, ctx, template_id):
        return SimpleNamespace(body=self.body)


class _Database:
    def __init__(self, held=False) -> None:
        self.held = held

    def in_transaction(self):
        return self.held


def _setup(found=False, store=None, people=None, held=False, judged=True):
    store = store or _Store((_policy(),))
    people = people or _People()
    classifier = _Classifier(found)
    publish = DraftModeration(
        (classifier,), PatternPiiDetector(), None, store, ModerationPolicyService(store))
    governor = Governor(
        None, None, None, None, None, people, None, store, None, _Database(held),
        words=classifier, publish=publish if judged else None)
    return governor, classifier, store, people


def _proposed(people, interaction=None) -> ProposedAction:
    return ProposedAction(
        action="conversations.reply", account_id=uuid4(), interaction_id=interaction,
        person_id=None, text=people.version.text, draft_id=people.version.draft_id,
        draft_version=1)


def _outcome(decision):
    return None if decision is None else decision.outcome


# -- the governor's step -------------------------------------------------------

@pytest.mark.parametrize("found, outcome", [(False, None), (True, Outcome.DENY), (None, Outcome.ASK)])
def test_the_verdict_allows_refuses_or_asks(found, outcome) -> None:
    governor, _, store, people = _setup(found)
    decision = run(governor.check_moderation(_ctx(), _proposed(people)))
    assert _outcome(decision) is outcome
    assert decision is None or decision.step is CheckStep.MODERATION
    assert store.records[0].subject_ref == f"draft_version:{people.version.id}"


def test_no_policy_and_no_list_allows_without_a_model() -> None:
    governor, classifier, _, people = _setup(True, store=_Store())
    assert run(governor.check_moderation(_ctx(), _proposed(people))) is None
    assert classifier.calls == 0


def test_with_no_judge_a_policy_asks_a_person() -> None:
    governor, _, _, people = _setup(judged=False)
    assert _outcome(run(governor.check_moderation(_ctx(), _proposed(people)))) is Outcome.ASK


def test_a_template_with_known_words_is_judged_and_other_extras_ask() -> None:
    template = {"template_id": str(uuid4())}
    for people, outcome in (
        (_People(extras=template, body="hello"), None),
        (_People(extras=template, body="other words"), Outcome.ASK),
        (_People(extras={"poll": ["a", "b"]}), Outcome.ASK),
    ):
        governor, _, _, _ = _setup(False, people=people)
        assert _outcome(run(governor.check_moderation(_ctx(), _proposed(people)))) is outcome


def test_the_handoff_reuses_the_answer_and_calls_no_model() -> None:
    governor, classifier, _, people = _setup(False)
    ctx, proposed = _ctx(), _proposed(people)
    assert run(governor.check_moderation(ctx, proposed, models=False)).outcome is Outcome.ASK
    assert classifier.calls == 0
    assert run(governor.check_moderation(ctx, proposed)) is None
    assert run(governor.check_moderation(ctx, proposed, models=False)) is None
    assert classifier.calls == 1


def test_no_model_is_asked_inside_a_transaction() -> None:
    governor, classifier, _, people = _setup(False, held=True)
    assert _outcome(run(governor.check_moderation(_ctx(), _proposed(people)))) is Outcome.ASK
    assert classifier.calls == 0


@pytest.mark.parametrize("held, outcome", [
    (ModerationAction.ALLOW, None),
    (ModerationAction.ESCALATE, Outcome.ASK),
    (ModerationAction.REQUIRE_APPROVAL, Outcome.ASK),
    (ModerationAction.BLOCK, Outcome.DENY),
    (ModerationAction.IGNORE, Outcome.DENY),
])
def test_what_triage_held_reaches_the_reply(held, outcome) -> None:
    governor, _, _, people = _setup(store=_Store(incoming=(held,)))
    assert _outcome(run(governor.check_moderation(_ctx(), _proposed(people, uuid4())))) is outcome


def test_the_final_gate_takes_a_floor_the_decision_cleared() -> None:
    governor, classifier, _, people = _setup(False)
    ctx, proposed = _ctx(), _proposed(people)
    ask = [SimpleNamespace(check="health_information")]
    assert run(governor._still_asking(ctx, proposed, ask, models=False)) == ask
    assert run(governor._still_asking(ctx, proposed, ask)) == []
    assert run(governor._still_asking(ctx, proposed, ask, models=False)) == []
    assert classifier.calls == 1


@pytest.mark.parametrize("stage, winner", [
    (ModerationStage.BEFORE_PUBLISH, ModerationAction.BLOCK),
    (ModerationStage.INCOMING, ModerationAction.ESCALATE),
])
def test_a_block_is_not_lost_to_an_escalation_on_what_goes_out(stage, winner) -> None:
    policy = ModerationPolicy(uuid4(), stage, (
        CheckRule(Check.TOXICITY, 0.5, ModerationAction.BLOCK),
        CheckRule(Check.THREAT, 0.5, ModerationAction.ESCALATE)))
    results = tuple(
        CheckResult(check, 1.0, Severity.HIGH, "t") for check in (Check.TOXICITY, Check.THREAT))
    service = ModerationPolicyService(_Store())
    assert run(service.decide(_ctx(), policy, results)).action is winner


# -- floors of Messenger and Instagram -----------------------------------------

@pytest.mark.parametrize("network", ["messenger", "instagram"])
def test_the_disclosure_floor_names_its_check(network) -> None:
    module = __import__(
        f"kazsocial.modules.networks.{network}.adapters.network", fromlist=["_floor_answers"])
    answers = module._floor_answers(ProposedAction(
        action="conversations.send_private", account_id=uuid4(), interaction_id=uuid4(),
        person_id=uuid4(), text="hello"))
    assert answers[f"{network}.floor.disclosure"].check == "automation_undisclosed"
    assert [floor for floor, verdict in answers.items() if verdict.check] == [
        f"{network}.floor.disclosure"]


# -- the flagged event ---------------------------------------------------------

class _Session:
    def __init__(self) -> None:
        self.calls = []

    async def execute(self, sql, args=()):
        self.calls.append((sql, args))
        return 1


class _Sql:
    def __init__(self, session) -> None:
        self.session = session

    async def transaction(self, ctx, work):
        return await work(self.session)


@pytest.mark.parametrize("action, events", [
    (ModerationAction.ALLOW, 0), (ModerationAction.FLAG, 1), (ModerationAction.BLOCK, 1),
    (ModerationAction.ESCALATE, 1),
])
def test_a_verdict_that_needs_attention_writes_one_event(action, events) -> None:
    session = _Session()
    found = CheckResult(Check.THREAT, 1.0, Severity.HIGH, "p", explanation="do not copy this")
    record = ModerationRecord(
        uuid4(), ModerationStage.INCOMING, ModerationVerdict(action, (found,)),
        datetime.now(timezone.utc), f"network_post:{uuid4()}")
    run(PostgresModerationStore({"database": _Sql(session)}).record_result(_ctx(), record))
    written = [args for sql, args in session.calls if "kazsocial_append_event" in sql]
    assert len(written) == events
    for args in written:
        assert args[2] == "moderation.flagged"
        payload = json.loads(args[5])
        assert payload["checks"] == ["threat"] and payload["action"] == action.value
        assert "do not copy" not in args[5]


# -- rights --------------------------------------------------------------------

def test_saving_policies_and_lists_needs_the_right() -> None:
    lists = BlocklistService(None)
    for call in (
        lambda ctx: ModerationPolicyService(None).save_policy(ctx, _policy()),
        lambda ctx: lists.save_list(ctx, Blocklist(uuid4(), "l", None)),
        lambda ctx: lists.add(ctx, ()),
        lambda ctx: lists.remove(ctx, uuid4(), ()),
    ):
        with pytest.raises(NotPermitted):
            run(call(_ctx("moderation.view")))


# -- incoming ------------------------------------------------------------------

class _Triage:
    def __init__(self, error=False) -> None:
        self.items, self.error = [], error

    async def triage(self, ctx, item):
        if self.error:
            raise RuntimeError("down")
        self.items.append(item)
        return ModerationVerdict(ModerationAction.ESCALATE, ())


class _Persons:
    async def get_person(self, ctx, person_id):
        return SimpleNamespace(external_user_id="u-1")


def _flows(triage) -> FlowService:
    return FlowService(
        None, _Persons(), None, None, None, None, None, triage=triage)


@pytest.mark.parametrize("visibility, subject", [
    (Visibility.PUBLIC, "network_post"), (Visibility.PRIVATE, "private_message"),
])
def test_a_new_interaction_is_triaged(visibility, subject) -> None:
    triage = _Triage()
    interaction = SimpleNamespace(
        id=uuid4(), account_id=uuid4(), person_id=uuid4(), text="words", language="ar",
        visibility=visibility)
    run(_flows(triage)._screen(_ctx(), interaction))
    item = triage.items[0]
    assert item.stage is ModerationStage.INCOMING and item.text == "words"
    assert item.external_user_id == "u-1" and item.subject_ref == f"{subject}:{interaction.id}"


def test_triage_that_cannot_run_stops_the_work_for_now() -> None:
    interaction = SimpleNamespace(
        id=uuid4(), account_id=uuid4(), person_id=None, text="words", language=None,
        visibility=Visibility.PUBLIC)
    with pytest.raises(CouldNotTell):
        run(_flows(_Triage(error=True))._screen(_ctx(), interaction))
