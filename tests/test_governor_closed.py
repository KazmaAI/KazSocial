"""Each governor step refuses when it cannot answer. An empty rule is an answer."""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.conversations.ports import FloorVerdict, ProposedAction
from kazsocial.modules.governor.ports import (
    BlackoutPeriod, BlackoutReason, CheckStep, Circuit, CircuitId, CircuitMode, CrisisLevel,
    CrisisMode, Decision, Outcome, PostingCaps, QuietAction, QuietHours, UseKind,
)
from kazsocial.modules.governor.services.decide import Governor




def _ctx(kind: ActorKind = ActorKind.SYSTEM) -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(kind, uuid4()), trace_id="closed",
        workspace_id=uuid4(),
    )


def _proposed(account_id, person_id=None, action="conversations.reply"):
    return ProposedAction(
        action=action, account_id=account_id, person_id=person_id, text="hello",
    )


class _People:
    def __init__(self, error=False, tags=("press",)):
        self.error = error
        self.account = SimpleNamespace(workspace_id=uuid4(), network="sample.network", handle="made")
        self.person = SimpleNamespace(tags=tags, external_user_id="ext")

    async def get_account(self, ctx, account_id):
        del ctx, account_id
        if self.error:
            raise RuntimeError("down")
        return self.account

    async def get_person(self, ctx, person_id):
        del ctx, person_id
        if self.error:
            raise RuntimeError("down")
        return self.person


class _Switches:
    def __init__(self, switch=None, error=False):
        self.switch = switch
        self.error = error

    async def engaged_for(self, ctx, **kwargs):
        del ctx, kwargs
        if self.error:
            raise RuntimeError("down")
        return self.switch


class _Network:
    def __init__(self, error=False):
        self.error = error

    async def check(self, ctx, proposed):
        del ctx, proposed
        if self.error:
            raise RuntimeError("down")
        return ()


class _Circuits:
    def __init__(self, rows=(), error=False):
        self.rows = rows
        self.error = error

    async def circuits(self, ctx, account_id):
        del ctx, account_id
        if self.error:
            raise RuntimeError("down")
        return self.rows


class _Policies:
    def __init__(self):
        self.error = False
        self.caps = None
        self.quiet = ()
        self.blackouts = ()
        self.crisis = "none"
        self.subjects = ()

    async def engagement_rules(self, ctx, account_id):
        del ctx, account_id

    async def escalations(self, ctx, state):
        del ctx, state
        return ()

    async def posting_caps(self, ctx, account_id):
        del ctx, account_id
        if self.error:
            raise RuntimeError("down")
        return self.caps

    async def quiet_hours(self, ctx):
        del ctx
        if self.error:
            raise RuntimeError("down")
        return self.quiet

    async def blackout_periods(self, ctx, since):
        del ctx, since
        if self.error:
            raise RuntimeError("down")
        return self.blackouts

    async def crisis_mode(self, ctx, workspace_id):
        del ctx
        if self.error or self.crisis == "raise":
            raise RuntimeError("down")
        if self.crisis == "watch":
            return CrisisMode(workspace_id, CrisisLevel.WATCH)
        if self.crisis == "active":
            return CrisisMode(workspace_id, CrisisLevel.ACTIVE)
        if self.crisis == "none":
            return CrisisMode(workspace_id, CrisisLevel.NONE)
        return None

    async def subject_policies(self, ctx):
        del ctx
        if self.error:
            raise RuntimeError("down")
        return self.subjects


class _Moderation:
    def __init__(self, policies=(), hits=(), error=False):
        self.policies_rows = policies
        self.hits = hits
        self.error = error

    async def policies(self, ctx, stage):
        del ctx, stage
        if self.error:
            raise RuntimeError("down")
        return self.policies_rows

    async def match_blocklists(self, ctx, folded_text, external_user_id, domains):
        del ctx, folded_text, external_user_id, domains
        if self.error:
            raise RuntimeError("down")
        return self.hits

    async def blocklists(self, ctx):
        del ctx
        return ()


class _Reg:
    """A registry double: one network, and the visibility of the shared actions."""

    def __init__(self, known=True, public=("conversations.reply", "x.quote"), private=()):
        self.known = known
        self.public = frozenset(public)
        self.private = frozenset(private)

    def get(self, kind, entry_id):
        if not self.known:
            raise KeyError(entry_id)
        if kind is RegistryKind.NETWORKS:
            return SimpleNamespace(
                value=SimpleNamespace(title=SimpleNamespace(en="Sample", ar="عيّنة")),
            )
        if kind is RegistryKind.PUBLIC_ACTIONS and entry_id in self.public:
            return SimpleNamespace(id=entry_id, module="sample")
        if kind is RegistryKind.PRIVATE_ACTIONS and entry_id in self.private:
            return SimpleNamespace(id=entry_id, module="sample")
        raise KeyError(entry_id)


class _Db:
    def __init__(self, values=None, error=False):
        self.values = {} if values is None else values
        self.error = error
        self.sqls: list[str] = []
        self.args: list[tuple] = []

    async def transaction(self, ctx, work):
        del ctx
        if self.error:
            raise RuntimeError("down")
        db = self

        class Session:
            async def fetch_value(self, sql, args):
                db.sqls.append(sql)
                db.args.append(args)
                if "kazsocial_option_enabled" in sql:
                    option = db.values.get("option")
                    if isinstance(option, dict):
                        return option.get(args[1])
                    return option
                if "kazsocial_member_active" in sql:
                    return db.values.get("member_active")
                if "profile_modules" in sql:
                    return db.values.get("module", True)
                if "kazsocial_tenant_setting_text" in sql:
                    return db.values.get(args[1])
                if "kazsocial_action_visibility" in sql:
                    if "visibility" in db.values:
                        return db.values["visibility"]
                    flag = db.values.get("public")
                    if flag is True:
                        return "public"
                    if flag is False:
                        return "unknown"
                    return None
                if "kazsocial_action_is_public" in sql:
                    return db.values.get("public")
                if "governor_decisions" in sql:
                    return db.values.get("count")
                return None

        return await work(Session())


class _Log:
    def __init__(self):
        self.rows: list[Decision] = []

    async def record(self, ctx, decision):
        del ctx
        self.rows.append(decision)


def _governor(people=None, switches=None, network=None, circuits=None, policies=None,
              moderation=None, registries=None, database=None, decisions=None, adapters=None):
    return Governor(
        circuits or _Circuits(), decisions or _Log(), switches or _Switches(),
        policies or _Policies(), None, people or _People(), network or _Network(),
        moderation or _Moderation(), registries if registries is not None else _Reg(), database,
        adapters,
    )


def _run(coro):
    return asyncio.run(coro)


def test_a_missing_database_refuses_on_its_own() -> None:
    """No database is not 'switched off' and not 'approval is unnecessary'."""
    people = _People()
    governor = _governor(people=people, database=None)
    proposed = _proposed(uuid4())

    async def check():
        feature = await governor.check_feature(_ctx(), proposed)
        approval = await governor.check_approval(_ctx(), proposed)
        return feature, approval

    feature, approval = _run(check())
    assert feature is not None and feature.reason.en == "The database is not configured."
    assert approval is not None and approval.reason.en == "The database is not configured."
    assert feature.outcome is Outcome.DENY and approval.outcome is Outcome.DENY


def test_a_read_error_and_a_missing_setting_refuse() -> None:
    people = _People()
    broken = _governor(people=people, database=_Db(error=True))
    empty = _governor(people=people, database=_Db({"public": True}))
    proposed = _proposed(uuid4())

    async def check():
        unread = await broken.check_feature(_ctx(), proposed)
        missing = await empty.check_approval(_ctx(), proposed)
        return unread, missing

    unread, missing = _run(check())
    assert unread is not None and unread.reason.en == "The feature could not be read."
    assert missing is not None and missing.reason.en == "Public approval is not set."


def test_a_disabled_reply_option_does_not_grant_while_the_network_stays_on() -> None:
    """The network can stay on while the reply action is off.

    The review's failure: the feature step reads only the network option, so
    a disabled reply option still grants.
    """
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.conversations.ports import AccountStatus

    registries = registries_at_start(find_builtin())
    people = _People()
    people.account.network = "x.network"
    people.account.status = AccountStatus.CONNECTED
    database = _Db({
        "option": {"x.network": True, "conversations.approval.reply": False},
        "module": True,
    })
    governor = _governor(people=people, database=database, registries=registries)
    decision = _run(governor.check_feature(_ctx(), _proposed(uuid4())))
    assert decision is not None and decision.outcome is Outcome.DENY
    assert any(
        len(args) > 1 and args[1] == "conversations.approval.reply" for args in database.args
    )


def test_the_feature_uses_the_account_network_and_not_a_platform_name() -> None:
    people = _People()
    database = _Db({"option": False})
    governor = _governor(people=people, database=database, registries=_Reg())
    proposed = _proposed(uuid4())
    decision = _run(governor.check_feature(_ctx(), proposed))
    assert decision is not None
    assert decision.reason.en == "Sample is switched off."
    assert decision.reason.ar == "عيّنة متوقف."
    assert database.args[0][1] == "sample.network"
    assert "x.network" not in decision.reason.en


def test_an_unknown_sql_visibility_is_refused() -> None:
    """SQL unknown is its own answer. It is not a private action, and it does not allow."""
    database = _Db({"visibility": "unknown", "governor.public_approval": "none"})
    governor = _governor(database=database)
    decision = _run(governor.check_approval(_ctx(), _proposed(uuid4())))
    assert decision is not None and decision.outcome is Outcome.DENY
    assert "unknown" in decision.reason.en
    disagreed = _Db({"visibility": "private", "governor.public_approval": "none"})
    governor = _governor(database=disagreed)
    clash = _run(governor.check_approval(_ctx(), _proposed(uuid4())))
    assert clash is not None and clash.outcome is Outcome.DENY


def test_public_actions_come_from_the_registry_function() -> None:
    """A kind outside the old six still asks when the function says it is public."""
    database = _Db({"public": True, "governor.public_approval": "required"})
    governor = _governor(database=database)
    decision = _run(governor.check_approval(_ctx(), _proposed(uuid4(), action="x.quote")))
    assert decision is not None and decision.outcome is Outcome.ASK
    assert any("kazsocial_action_visibility" in sql for sql in database.sqls)
    private = _Db({"visibility": "private", "governor.private_approval": "none"})
    governor = _governor(
        database=private, registries=_Reg(public=(), private=("conversations.reply",)),
    )
    assert _run(governor.check_approval(_ctx(), _proposed(uuid4()))) is None


def test_each_step_refuses_when_it_cannot_answer() -> None:
    proposed = _proposed(uuid4(), person_id=uuid4())
    ctx = _ctx()

    async def check():
        stop = await _governor(switches=_Switches(error=True)).check_stop_all(ctx, proposed)
        floors = await _governor(network=_Network(error=True)).check_network_floors(ctx, proposed)
        circuit = await _governor(circuits=_Circuits(error=True)).check_circuit(
            ctx, proposed, UseKind.MENTION,
        )
        no_use = await _governor().check_circuit(ctx, proposed, None)
        quota = await _governor(policies=_Policies()).check_quota(ctx, proposed)
        policies = _Policies()
        policies.error = True
        unread_quota = await _governor(policies=policies).check_quota(ctx, proposed)
        subject = await _governor(policies=policies).check_subject(ctx, proposed)
        moderation = await _governor(moderation=_Moderation(error=True)).check_moderation(ctx, proposed)
        return stop, floors, circuit, no_use, quota, unread_quota, subject, moderation

    stop, floors, circuit, no_use, quota, unread_quota, subject, moderation = _run(check())
    assert stop is not None and stop.reason.en == "The stop-all switch could not be read."
    assert floors is not None and floors.reason.en == "The network rules could not be read."
    assert circuit is not None and circuit.reason.en == "The circuit could not be read."
    assert no_use is not None and no_use.reason.en == "The circuit use is not known."
    assert quota is None
    assert unread_quota is not None and unread_quota.reason.en == "The quota rules could not be read."
    assert subject is not None and subject.reason.en == "The subject rules could not be read."
    assert moderation is not None and moderation.reason.en == "Moderation could not be read."
    assert {item.outcome for item in (stop, floors, circuit, no_use, unread_quota, subject, moderation)} == {
        Outcome.DENY,
    }


def test_subject_and_moderation_refuse_when_a_rule_cannot_be_classified() -> None:
    policies = _Policies()
    policies.subjects = (SimpleNamespace(archived=False),)
    governor = _governor(policies=policies, moderation=_Moderation(policies=(object(),)))
    proposed = _proposed(uuid4())
    subject = _run(governor.check_subject(_ctx(), proposed))
    moderation = _run(governor.check_moderation(_ctx(), proposed))
    assert subject is not None and subject.reason.en == "The subject could not be classified."
    assert moderation is not None and moderation.reason.en == "Moderation could not classify the text."
    assert subject.step is CheckStep.SUBJECT and moderation.step is CheckStep.MODERATION


def test_open_allowlist_and_closed_follow_the_documented_modes() -> None:
    person = uuid4()
    other = uuid4()
    account = uuid4()
    allow = Circuit(
        id=CircuitId(uuid4()), account_id=account, use=UseKind.MENTION, mode=CircuitMode.ALLOWLIST,
        allowed_people=(person,),
    )
    closed = Circuit(
        id=CircuitId(uuid4()), account_id=account, use=UseKind.MENTION, mode=CircuitMode.CLOSED,
        allowed_people=(),
    )
    opened = Circuit(
        id=CircuitId(uuid4()), account_id=account, use=UseKind.MENTION, mode=CircuitMode.OPEN,
        per_person_per_day=1,
    )
    database = _Db({"count": 1, "governor.circuit.default": "closed"})

    async def check():
        listed = _governor(circuits=_Circuits((allow,)), moderation=_Moderation())
        inside = await listed.check_circuit(_ctx(), _proposed(account, person), UseKind.MENTION)
        outside = await listed.check_circuit(_ctx(), _proposed(account, other), UseKind.MENTION)
        shut = _governor(
            circuits=_Circuits((closed,)), database=_Db({"member_active": True}),
        )
        member = await shut.check_circuit(
            _ctx(ActorKind.MEMBER), _proposed(account, other), UseKind.MENTION,
        )
        system = await shut.check_circuit(_ctx(), _proposed(account, other), UseKind.MENTION)
        limited = _governor(
            circuits=_Circuits((opened,)), moderation=_Moderation(), database=database,
        )
        past = await limited.check_circuit(_ctx(), _proposed(account, person), UseKind.MENTION)
        listed = _Moderation(hits=(SimpleNamespace(list_id=1),))
        blocked = _governor(circuits=_Circuits((opened,)), moderation=listed)
        held = await blocked.check_circuit(_ctx(), _proposed(account, person), UseKind.MENTION)
        default = _governor(database=database, moderation=_Moderation())
        government = await default.check_circuit(_ctx(), _proposed(account, other), UseKind.MENTION)
        wide = _governor(
            database=_Db({"governor.circuit.default": "wide"}), moderation=_Moderation(),
        )
        unknown = await wide.check_circuit(_ctx(), _proposed(account, other), UseKind.MENTION)
        return inside, outside, member, system, past, held, government, unknown

    inside, outside, member, system, past, held, government, unknown = _run(check())
    assert inside is None
    assert outside is not None and outside.reason.en == "This person is outside the circuit."
    assert member is None
    assert system is not None and system.reason.en == "This person is outside the circuit."
    assert past is not None and past.reason.en == "This person is past the daily limit."
    assert held is not None and held.reason.en == "This person is on the blocklist."
    assert government is not None and government.reason.en == "This person is outside the circuit."
    assert unknown is not None and unknown.reason.en == "The circuit mode is not known."


def test_quota_rules_that_cannot_be_counted_or_that_apply_refuse() -> None:
    policies = _Policies()
    policies.caps = PostingCaps(account_id=uuid4(), posts_per_day=1)
    capped = _run(_governor(policies=policies).check_quota(_ctx(), _proposed(uuid4())))
    assert capped is not None and capped.reason.en == "The posting cap could not be counted."
    policies.caps = None
    policies.quiet = (QuietHours(
        id=uuid4(), weekdays=tuple(range(7)), start=time.min, end=time.max,
        time_zone="UTC", action=QuietAction.HOLD,
    ),)
    held = _run(_governor(policies=policies).check_quota(_ctx(), _proposed(uuid4())))
    assert held is not None and held.outcome is Outcome.HOLD
    policies.quiet = ()
    now = datetime.now(timezone.utc)
    policies.blackouts = (BlackoutPeriod(
        id=uuid4(), reason=BlackoutReason.CUSTOM, start=now - timedelta(hours=1),
        end=now + timedelta(days=1), allow_essential=True,
    ),)
    blackout = _run(_governor(policies=policies).check_quota(_ctx(), _proposed(uuid4())))
    assert blackout is not None and blackout.reason.en == "A blackout period is in force."
    policies.blackouts = ()
    policies.crisis = "watch"
    watch = _run(_governor(policies=policies).check_quota(_ctx(), _proposed(uuid4())))
    assert watch is not None and watch.outcome is Outcome.ASK
    policies.crisis = "active"
    active = _run(_governor(policies=policies).check_quota(_ctx(), _proposed(uuid4())))
    assert active is not None and active.reason.en == "Crisis mode allows a holding statement only."


def test_a_stop_switch_that_is_on_is_not_a_read_error() -> None:
    governor = _governor(switches=_Switches(switch=object()))
    decision = _run(governor.check_stop_all(_ctx(), _proposed(uuid4())))
    assert decision is not None and decision.reason.en == "The stop-all switch is on."
    # A deletion is not exempt: the same switch stops it, and it still asks.
    deleted = _proposed(uuid4(), action="conversations.delete")
    stopped = _run(governor.check_stop_all(_ctx(), deleted))
    assert stopped is not None and stopped.step is CheckStep.STOP_ALL
    asked = _run(_governor(
        registries=_Reg(public=("conversations.delete",)),
    ).check_approval(_ctx(), deleted, requires_approval=True))
    assert asked is not None and asked.outcome is Outcome.ASK
    assert asked.reason.en and asked.reason.ar


def test_an_unreadable_list_refuses_instead_of_allowing() -> None:
    account = uuid4()
    circuit = Circuit(
        id=CircuitId(uuid4()), account_id=account, use=UseKind.MENTION, mode=CircuitMode.ALLOWLIST,
        allowed_lists=("list-1",),
    )
    governor = _governor(circuits=_Circuits((circuit,)))
    decision = _run(governor.check_circuit(_ctx(), _proposed(account, uuid4()), UseKind.MENTION))
    assert decision is not None and decision.reason.en == "The network list could not be read."
    assert decision.outcome is Outcome.DENY


class _FloorEntry:
    def __init__(self, kind, entry_id, module):
        self.kind = kind
        self.id = entry_id
        self.module = module


class _FloorReg:
    """The account's network and the floors its module declares."""

    def __init__(self, floors, extra=()):
        self.entries = (
            _FloorEntry(RegistryKind.NETWORKS, "sample.network", "sample"),
            *(_FloorEntry(RegistryKind.FLOORS, floor, "sample") for floor in floors),
            *extra,
        )

    def get(self, kind, entry_id):
        for entry in self.entries:
            if entry.kind is kind and entry.id == entry_id:
                return entry
        raise KeyError(entry_id)


class _VerdictNetwork:
    def __init__(self, rows):
        self.rows = rows

    async def check(self, ctx, proposed):
        del ctx, proposed
        return self.rows


def _floor_decision(floors, rows, extra=()):
    network = _VerdictNetwork(rows)
    governor = _governor(network=network, registries=_FloorReg(floors, extra))
    return _run(governor.check_network_floors(_ctx(), _proposed(uuid4())))


def test_a_network_that_declares_no_floors_is_refused() -> None:
    """The governor and the check agree: a network with no floors does not pass."""
    decision = _floor_decision((), ())
    assert decision is not None
    assert decision.outcome is Outcome.DENY
    assert "no floors" in decision.reason.en


def test_a_missing_floor_verdict_refuses() -> None:
    decision = _floor_decision(("sample.floor.one",), ())
    assert decision is not None and decision.reason.en == "A declared floor has no verdict."
    partial = _floor_decision(
        ("sample.floor.one", "sample.floor.two"),
        (FloorVerdict("sample.floor.one", True),),
    )
    assert partial is not None and partial.reason.en == "A declared floor has no verdict."


def test_an_unknown_or_duplicate_floor_verdict_refuses() -> None:
    unknown = _floor_decision(
        ("sample.floor.one",),
        (FloorVerdict("sample.floor.one", True), FloorVerdict("sample.floor.other", True)),
    )
    assert unknown is not None and unknown.reason.en == "A floor verdict is not declared for this network."
    other_network = (
        _FloorEntry(RegistryKind.NETWORKS, "other.network", "other"),
        _FloorEntry(RegistryKind.FLOORS, "other.floor.one", "other"),
    )
    borrowed = _floor_decision(
        ("sample.floor.one",),
        (FloorVerdict("sample.floor.one", True), FloorVerdict("other.floor.one", True)),
        other_network,
    )
    assert borrowed is not None
    assert borrowed.reason.en == "A floor verdict is not declared for this network."
    duplicate = _floor_decision(
        ("sample.floor.one",),
        (FloorVerdict("sample.floor.one", True), FloorVerdict("sample.floor.one", True)),
    )
    assert duplicate is not None and duplicate.reason.en == "A floor has more than one verdict."


class _Calls:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    async def check(self, ctx, proposed):
        del ctx, proposed
        self.calls += 1
        return self.rows


class _ByAccount:
    def __init__(self, networks):
        self.networks = networks

    async def get_account(self, ctx, account_id):
        del ctx
        return SimpleNamespace(workspace_id=uuid4(), network=self.networks[account_id], handle="made")


class _OwnAdapters:
    def __init__(self, networks):
        self.networks = networks

    def network(self, network_id):
        return self.networks[network_id]


def test_each_account_is_checked_only_against_its_own_network() -> None:
    """Two installed networks. A refusal on one does not ask the other.

    The single injected adapter is the step 9 path. It is not used once a
    registry is given.
    """
    account_a, account_b = uuid4(), uuid4()
    reason = SimpleNamespace(en="no", ar="لا")
    alpha = _Calls((FloorVerdict("alpha.floor.one", False, reason=reason),))
    beta = _Calls((FloorVerdict("beta.floor.one", True),))
    injected = _Calls((FloorVerdict("sample.floor.one", True),))
    registries = _FloorReg(
        ("alpha.floor.one",),
        (
            _FloorEntry(RegistryKind.NETWORKS, "beta.network", "beta"),
            _FloorEntry(RegistryKind.FLOORS, "beta.floor.one", "beta"),
        ),
    )
    registries.entries = (
        _FloorEntry(RegistryKind.NETWORKS, "alpha.network", "alpha"),
        _FloorEntry(RegistryKind.FLOORS, "alpha.floor.one", "alpha"),
        _FloorEntry(RegistryKind.NETWORKS, "beta.network", "beta"),
        _FloorEntry(RegistryKind.FLOORS, "beta.floor.one", "beta"),
    )
    governor = _governor(
        people=_ByAccount({account_a: "alpha.network", account_b: "beta.network"}),
        network=injected, registries=registries,
        adapters=_OwnAdapters({"alpha.network": alpha, "beta.network": beta}),
    )
    denied = _run(governor.check_network_floors(_ctx(), _proposed(account_a)))
    assert denied is not None and denied.floor_ids == ("alpha.floor.one",)
    assert alpha.calls == 1 and beta.calls == 0 and injected.calls == 0
    allowed = _run(governor.check_network_floors(_ctx(), _proposed(account_b)))
    assert allowed is None
    assert alpha.calls == 1 and beta.calls == 1 and injected.calls == 0


def test_a_complete_floor_answer_allows_and_a_refusal_keeps_its_id() -> None:
    """A declared floor with a true verdict allows. A shared floor may be answered too.

    An empty declaration is a refusal. ``test_a_network_that_declares_no_floors_is_refused``
    owns that case.
    """
    complete = _floor_decision(
        ("sample.floor.one",),
        (FloorVerdict("sample.floor.one", True),),
    )
    assert complete is None
    shared = (_FloorEntry(RegistryKind.FLOORS, "conversations.floor.private_opt_out", "conversations"),)
    answered = _floor_decision(
        ("sample.floor.one",),
        (
            FloorVerdict("sample.floor.one", True),
            FloorVerdict("conversations.floor.private_opt_out", True),
        ),
        shared,
    )
    assert answered is None
    refused = _floor_decision(
        ("sample.floor.one",),
        (FloorVerdict("sample.floor.one", False, reason=SimpleNamespace(en="no", ar="لا")),),
    )
    assert refused is not None and refused.floor_ids == ("sample.floor.one",)
