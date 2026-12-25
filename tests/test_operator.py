"""The operator's parts: notices that cannot block, local files, the model policy, the config file."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial import composition
from kazsocial.composition import commands, policy_from
from kazsocial.composition.first_flows import ask_first
from kazsocial.composition.desks import DeskDirectory
from kazsocial.config import deployment
from kazsocial.kernel import loader
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import ConfigError, NotWired, RefusedBeforeEffect
from kazsocial.kernel.jobs import JobRun
from kazsocial.kernel.registry import registries_at_start
from kazsocial.kernel.webhooks import address_of, challenge_headers, challenged_with
from kazsocial.modules.audit import jobs as audit_jobs
from kazsocial.modules.channels.notifications import NotificationPreferences
from kazsocial.modules.channels.services.notifications import NotificationService
from kazsocial.modules.conversations.ports import Visibility
from kazsocial.modules.conversations.services.accounts import AccountConnectService
from kazsocial.modules.events import jobs
from kazsocial.modules.governor.ports import ApprovalMode, ApprovalPolicy, ApprovalPolicyId
from kazsocial.modules.networks.x.services.accounts import XAccountService
from kazsocial.modules.runtime.ports import NetworkWebhookReply
from kazsocial.modules.storage.adapters.objects.local import LocalObjectStore

run = asyncio.run


def _ctx() -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")


class _Events:
    """``domain_events`` rows, as the job's query selects them."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, seq: int) -> str:
        key = str(uuid4())
        self.rows.append({
            "id": key, "seq": seq, "event_type": "x.happened", "workspace_id": None,
            "aggregate_type": "thing", "aggregate_id": "1", "payload": {},
        })
        return key

    async def transaction(self, ctx, work):
        store = self

        class _Session:
            async def fetch_value(self, sql, params):
                return 0  # nothing is old enough to settle

            async def fetch_all(self, sql, params):
                _, low, seen = params[:3]
                found = [r for r in store.rows if r["seq"] > low and r["seq"] not in seen]
                return sorted(found, key=lambda r: r["seq"])[:100]

        return await work(_Session())


class _Notifications:
    def __init__(self, bad: str = "") -> None:
        self.bad, self.got = bad, []

    async def on_event(self, ctx, event_type, payload):
        if payload["event_id"] == self.bad:
            raise ValueError("secret words")
        self.got.append(payload["event_id"])


def test_a_late_event_with_a_lower_number_is_not_lost() -> None:
    events, notices = _Events(), _Notifications()
    later = events.add(2)
    step = JobRun({"database": events, "notifications": notices})
    run(jobs.JOBS[0].step(_ctx(), step))
    earlier = events.add(1)
    run(jobs.JOBS[0].step(_ctx(), step))
    run(jobs.JOBS[0].step(_ctx(), step))
    assert notices.got == [later, earlier]


def test_an_event_that_always_fails_is_set_aside_and_the_rest_go_on(caplog) -> None:
    events = _Events()
    bad, good = events.add(1), events.add(2)
    notices = _Notifications(bad)
    step = JobRun({"database": events, "notifications": notices})
    for _ in range(8):
        run(jobs.JOBS[0].step(_ctx(), step))
    assert notices.got == [good]
    said = [r.getMessage() for r in caplog.records if "set aside" in r.getMessage()]
    assert len(said) == 1 and bad in said[0] and "x.happened" in said[0]
    assert "secret words" not in caplog.text


def test_files_are_kept_apart_by_organisation_and_really_deleted(tmp_path: Path) -> None:
    store = LocalObjectStore({"folder": str(tmp_path / "objects")})
    one, two = _ctx(), _ctx()

    async def go():
        await store.put(one, "../../outside", b"abc")
        assert await store.get(one, "../../outside") == b"abc"
        assert await store.head(two, "../../outside") is None
        assert [o.key for o in await store.list_objects(one)] == ["../../outside"]
        assert await store.delete(one, "../../outside") is True
        assert await store.delete(one, "../../outside") is False

    run(go())
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_a_file_under_hold_stays_and_a_large_one_is_refused(tmp_path: Path) -> None:
    store = LocalObjectStore({"folder": str(tmp_path), "max_bytes": 4})
    ctx = _ctx()

    async def go():
        await store.put(ctx, "a/1", b"abcd")
        await store.set_retention(ctx, "a/1", retain_until=None, legal_hold=True)
        with pytest.raises(RefusedBeforeEffect):
            await store.delete_prefix(ctx, "a/")
        with pytest.raises(RefusedBeforeEffect):
            await store.put(ctx, "a/2", b"abcde")
        assert await store.get(ctx, "a/1") == b"abcd"

    run(go())


def test_the_model_policy_stays_at_home_unless_the_profile_lets_text_out() -> None:
    nothing = dict(local_only=False, redact=False, enforce=False, region=None)
    assert policy_from(applied=False, **nothing).local_only
    assert not policy_from(applied=True, **nothing).local_only
    assert policy_from(applied=True, **{**nothing, "enforce": True}).local_only
    bound = policy_from(applied=True, **{**nothing, "enforce": True, "region": "kw"})
    assert bound.regions == frozenset({"kw"}) and not bound.local_only


def test_the_challenge_reads_its_headers_only_while_asked() -> None:
    assert dict(challenge_headers()) == {}
    with challenged_with({"x-made-up": "1"}):
        assert dict(challenge_headers()) == {"x-made-up": "1"}
    assert dict(challenge_headers()) == {}


def test_the_configuration_says_what_is_missing_and_holds_no_secret(tmp_path: Path) -> None:
    path = tmp_path / "kazsocial.toml"
    path.write_text('[database]\npassword = "made-up"\n', encoding="utf-8")
    problems = " ".join(deployment.check_config(path))
    assert "password" in problems and "made-up" not in problems
    assert "public_url" in problems and "master_key_file" in problems
    assert any("\u0600" <= letter <= "\u06ff" for letter in problems)


def test_a_command_without_a_configuration_file_is_refused(monkeypatch, caplog) -> None:
    monkeypatch.delenv("KAZSOCIAL_CONFIG", raising=False)
    caplog.set_level(logging.ERROR)
    assert deployment.main(["worker"]) != 0
    assert "--config" in caplog.text
    assert deployment.main(["add-bot", "--token", "made-up-secret"]) != 0
    assert "made-up-secret" not in caplog.text


def test_a_broken_audit_chain_is_told_to_the_operator(caplog) -> None:
    class _Audit:
        def __init__(self, broken_at):
            self.broken_at = broken_at

        async def verify_chain(self, ctx):
            return SimpleNamespace(broken_at=self.broken_at)

    step = audit_jobs.JOBS[0].step
    run(step(_ctx(), JobRun({"audit": _Audit(None)})))
    assert "broken" not in caplog.text
    run(step(_ctx(), JobRun({"audit": _Audit(7)})))
    assert "broken at record 7" in caplog.text


def test_a_wired_eraser_left_out_stops_the_start() -> None:
    modules = [m for m in loader.find_modules() if m.id == "governor"]
    with pytest.raises(ConfigError, match="governor.erasure.subjects"):
        composition._check_erasers(modules, ())
    composition._check_erasers(modules, (SimpleNamespace(option_id="governor.erasure.subjects"),))


def test_a_persons_request_about_their_data_is_recorded_before_the_agent() -> None:
    seen: list = []

    class _Conversations:
        async def get_person(self, ctx, person_id):
            return SimpleNamespace(external_user_id="made-up")

    class _Consent:
        async def answer(self, ctx, subject, text, **given):
            seen.append(("answer", subject.key, given["question_ref"]))

    class _Requests:
        async def receive(self, ctx, kind, subject, *, channel, source_ref=None):
            seen.append(("request", kind.value, channel, source_ref))

    reader = composition._Privacy(None, _Conversations(), None, None, _Consent(), _Requests())
    item = SimpleNamespace(
        visibility=Visibility.PRIVATE, person_id=uuid4(), network="instagram.network",
        text="delete my data", id=uuid4())
    run(reader.read(_ctx(), item))
    assert seen == [
        ("answer", "instagram.network:made-up", ""),
        ("request", "delete", "private_message", item.id)]


@pytest.mark.parametrize("kept", ["", "another reply entirely"], ids=["words-erased", "edited-out"])
def test_the_question_a_person_was_sent_is_found_by_that_person(kept) -> None:
    draft, person, refs = uuid4(), uuid4(), []

    class _Conversations:
        async def get_person(self, ctx, person_id):
            return SimpleNamespace(external_user_id="made-up")

        async def consent_question_sent(self, ctx, person_id):
            return (draft, kept) if person_id == person else None

    class _Consent:
        async def answer(self, ctx, subject, text, **given):
            refs.append(given["question_ref"])

    reader = composition._Privacy(None, _Conversations(), None, None, _Consent(), None)
    item = SimpleNamespace(
        visibility=Visibility.PRIVATE, person_id=person, network="instagram.network",
        text="yes", id=uuid4())
    run(reader.read(_ctx(), item))
    # Words that were erased are trusted to the note; words without the question are not it.
    assert refs == ["" if kept else str(draft)]


def test_one_message_makes_one_record_in_the_database() -> None:
    root = Path(composition.__file__).parents[1] / "modules"
    once = (root / "privacy" / "migrations" / "0008_once_per_message.sql").read_text("utf-8")
    assert "create unique index consent_records_answer_once" in once
    assert "create unique index data_subject_requests_source_once" in once
    marked = (root / "conversations" / "migrations" / "0061_consent_asked.sql")
    assert "consent_asked_at" in marked.read_text("utf-8")


class _Chat:
    """The member's linked chat: every send arrives."""

    def __init__(self) -> None:
        self.about = []

    async def send_to_member(self, ctx, member_id, message, once, request_id=None):
        self.about.append((once, request_id))
        return SimpleNamespace(outcome=Outcome.DONE)


class _NoticeStore:
    """The rules of one organisation, the members each reference names, and what was stored."""

    def __init__(self, rules=(), members=()) -> None:
        self.rules, self.members = tuple(rules), tuple(members)
        self.asked, self.made = [], {}

    async def rules_for(self, ctx, event_type, *, workspace_id, account_id):
        return self.rules

    async def recipients(self, ctx, ref, *, request_id, workspace_id, account_id):
        self.asked.append((str(ref.kind), ref.ref, request_id))
        return self.members

    async def get_preferences(self, ctx, member_id):
        return NotificationPreferences()

    async def create(self, ctx, notification):
        key = (notification.member_id, notification.message.data["dedupe_key"])
        return self.made.setdefault(key, notification)

    async def set_state(self, ctx, notice_id, state):
        return None


@pytest.mark.parametrize(("event", "kind", "ref"), [
    ("approvals.requested", "approvers", ""),
    ("governor.escalation_raised", "permission", "escalation.view"),
    ("governor.crisis_changed", "permission", "escalation.view"),
])
def test_what_waits_for_a_person_is_told_once_also_with_no_rule(event, kind, ref) -> None:
    store = _NoticeStore(members=(uuid4(),))
    service = NotificationService(store, {}, None)
    payload = {"event_id": str(uuid4()), "request_id": str(uuid4())}

    async def check():
        service.channels = chat
        assert await service.on_event(_ctx(), event, payload) == 1
        assert await service.on_event(_ctx(), event, payload) == 0

    chat = _Chat()

    run(check())
    # Every send names one outbox id, so the chat gets one message, and says which
    # request its words belong to.
    assert len(set(chat.about)) == 1 and chat.about[0][1] == UUID(payload["request_id"])
    assert [(k, r) for k, r, _ in store.asked][0] == (kind, ref)
    assert len(store.made) == 1


def test_an_event_nobody_is_told_of_by_default_stays_quiet() -> None:
    store = _NoticeStore(members=(uuid4(),))
    service = NotificationService(store, {}, None)
    assert run(service.on_event(_ctx(), "audit.appended", {"event_id": str(uuid4())})) == 0
    assert store.asked == []


def test_a_waiting_approval_is_written_as_an_event_by_the_database() -> None:
    found = (Path(composition.__file__).parents[1] / "modules" / "governor" / "migrations"
             / "0037_approval_requested.sql").read_text(encoding="utf-8")
    assert "approvals.requested" in found and "after insert on approval_requests" in found


def test_the_rules_of_an_organisation_can_be_written() -> None:
    built = composition._rule_services(object(), object(), object(), None)
    assert set(built) == {"approvals", "timing", "engagement", "escalation", "crisis"}


def test_a_due_organisation_is_purged_by_a_command_of_the_operator(monkeypatch) -> None:
    assert deployment._COMMANDS["purge-organisation"] == ("organisation",)
    opened: list = []
    monkeypatch.setattr(commands, "PostgresDatabase", lambda config: opened.append(config))
    with pytest.raises(ConfigError, match="--organisation"):
        run(commands._purge({}, {"organisation": "not-an-id"}, None, None, None))
    assert opened == []


def test_a_restore_erases_the_forgotten_again_as_the_owner() -> None:
    assert deployment._COMMANDS["restore-forgets"] == ()
    root = Path(composition.__file__).parents[3]
    script = (root / "deploy" / "backup" / "restore.sh").read_text(encoding="utf-8")
    assert "operator restore-forgets" in script.replace("\\\n    ", "")


class _FirstRules:
    """The policies and flows of one made-up organisation."""

    def __init__(self, *policies) -> None:
        self.policies, self.made = list(policies), []

    async def list_policies(self, ctx):
        assert "approval.view" in ctx.permissions
        return tuple(self.policies)

    async def save_policy(self, ctx, policy):
        assert "approval_policy.manage" in ctx.permissions
        self.policies.append(policy)
        return policy

    async def flows(self, ctx):
        assert "behaviour.view" in ctx.permissions
        return tuple(self.made)

    async def create(self, ctx, flow):
        assert "behaviour.manage" in ctx.permissions
        self.made.append(flow)


def _account(network="instagram.network"):
    return SimpleNamespace(id=uuid4(), network=network, handle="made_up", workspace_id=uuid4())


def test_a_connected_account_gets_a_flow_whose_replies_wait_for_a_person() -> None:
    rules, account = _FirstRules(), _account()
    run(ask_first(_ctx(), rules, rules, account))
    [policy], [flow] = rules.policies, rules.made
    assert policy.action_types == {"conversations.send_private"}
    # For every account: the flow is for the network, and names a policy that fits each one.
    assert not policy.account_ids and policy.workspace_id is None
    assert (flow.action_id, flow.approval.value) == ("flows.send_private", "policy")
    assert flow.approval_policy_id == policy.id and flow.network_id == account.network


def test_the_first_flows_are_made_once() -> None:
    rules, account = _FirstRules(), _account("x.network")
    run(ask_first(_ctx(), rules, rules, account))
    first = (len(rules.policies), len(rules.made))
    assert first == (2, 4)  # public replies and private messages
    run(ask_first(_ctx(), rules, rules, account))
    run(ask_first(_ctx(), rules, rules, _account("x.network")))
    assert (len(rules.policies), len(rules.made)) == first


def test_the_first_flow_names_the_policy_the_organisation_already_has() -> None:
    theirs = ApprovalPolicy(
        ApprovalPolicyId(uuid4()), "Theirs", frozenset({"conversations.send_private"}),
        ApprovalMode.FOUR_EYES)
    rules = _FirstRules(theirs)
    run(ask_first(_ctx(), rules, rules, _account()))
    assert rules.policies == [theirs] and rules.made[0].approval_policy_id == theirs.id


def test_connecting_on_the_web_tells_the_account_to_the_hook() -> None:
    told: list = []
    account = SimpleNamespace(
        id=uuid4(), workspace_id=uuid4(), external_id="1", closed=False, status="connected")

    class _Store:
        async def accounts(self, ctx, workspace_id, network_id):
            return ()

        async def note_account_action(self, ctx, *args):
            return None

    class _Adapter:
        async def finish_connect(self, ctx, state, code):
            return account

        async def connect_with_keys(self, ctx, workspace_id, keys):
            return account

    async def hook(ctx, account_id):
        told.append(account_id)

    networks = SimpleNamespace(network=lambda _: _Adapter(), intake=lambda _: "poll")
    service = AccountConnectService(networks, _Store(), None, connected=hook)
    run(service.finish(_ctx(), "instagram.network", account.workspace_id, "s", "c"))
    run(service.connect_with_keys(_ctx(), "whatsapp.network", account.workspace_id, {}))
    assert told == [account.id, account.id]


def test_signing_in_to_x_tells_the_account_to_the_hook() -> None:
    told: list = []
    found = SimpleNamespace(id=uuid4())

    class _Auth:
        async def oauth2_exchange(self, ctx, callback):
            return SimpleNamespace(x_user="1")

    class _Records:
        async def account_by_x_user(self, ctx, x_user):
            return found

    async def hook(ctx, account_id):
        told.append(account_id)

    service = XAccountService(_Auth(), None, _Records(), None, None, None, None)
    service.connected = hook
    assert run(service.complete_connection(_ctx(), object())) is found
    assert told == [found.id]


def test_add_model_writes_through_the_one_model_service(monkeypatch) -> None:
    calls: list = []

    class _Admin:
        def __init__(self, store, vault) -> None:
            pass

        async def add_provider(self, ctx, option_id, name, **given):
            assert "model.manage" in ctx.permissions and given["key"] == "made-up-key"
            calls.append(("provider", option_id, name))
            return uuid4()

        async def set_route(self, ctx, role, primary, **given):
            calls.append(("route", role.value))

    class _Routes:
        def __init__(self, config) -> None:
            pass

        async def routes(self, ctx, workspace_id):
            return ()

    monkeypatch.setattr(commands, "ModelAdminService", _Admin)
    monkeypatch.setattr(commands, "PostgresModelStore", _Routes)
    run(commands._add_model(
        {"type": "openai_compatible", "name": "main", "model": "made-up"},
        lambda prompt: "made-up-key", [].append, None, None, _ctx()))
    assert calls[0] == ("provider", "model.provider.openai_compatible", "main")
    assert {kind for kind, *_ in calls[1:]} == {"route"}


def test_every_part_that_is_off_says_why_in_both_languages(caplog) -> None:
    with caplog.at_level(logging.WARNING):
        composition._say_off({"files": composition._NO_FILES})
    assert "Off: files" in caplog.text and "متوقف" in caplog.text


@pytest.mark.parametrize("line", [
    '[web]\nlisten_port = "eighty"', '[database]\nport = "x"', '[objects]\nmax_mb = "big"',
    '[models]\nallow_private = "false"', '[web]\ntrusted_proxies = "10.0.0.1"',
])
def test_a_setting_of_the_wrong_kind_is_named(tmp_path, line) -> None:
    file = tmp_path / "kazsocial.toml"
    file.write_text(line, encoding="utf-8")
    _, problems = deployment._read_config(file)
    name = line.split("\n")[1].split(" =")[0]
    assert len(problems) == 1 and name in problems[0]


@pytest.mark.parametrize(("applied", "said"), [
    ([], "migrate"),
    ([("core", "0001"), ("core", "9999")], "newer"),
    ([("core", "0001")], None),
])
def test_a_start_on_the_wrong_schema_says_so(monkeypatch, applied, said) -> None:
    class _Migrator:
        def __init__(self, config) -> None:
            pass

        async def applied(self):
            return [SimpleNamespace(source=source, version=version) for source, version in applied]

        async def verify(self):
            return []

    monkeypatch.setattr(commands, "PostgresMigrator", _Migrator)
    monkeypatch.setattr(commands, "_dsn_config", lambda config, owner=False: {})
    monkeypatch.setattr(
        commands, "discover_migrations",
        lambda modules: [SimpleNamespace(source="core", version="0001")])
    if said is None:
        run(commands.check_schema({}))
        return
    with pytest.raises(ConfigError, match=said):
        run(commands.check_schema({}))


def test_the_webhook_address_names_no_platform_and_its_route_answers() -> None:
    from test_web_api import _app, _call

    seen = []

    class _Host:
        async def receive_webhook(self, key, method, query, headers, body):
            seen.append((key, method, headers.get("webhook-request-origin")))
            return NetworkWebhookReply(body=b"{}", headers={"content-type": "application/json"})

    address = address_of(commands.network_hook("https://a.example/"), "made-up")
    assert address == "https://a.example/v1/hooks/networks/made-up"

    async def scenario():
        app = _app(host=_Host())
        return await _call(
            app, "GET", "/v1/hooks/networks/made-up", cookie=False, origin=None,
            headers=(("webhook-request-origin", "platform.example"),))

    status, _, _ = run(scenario())
    assert status == 200 and seen == [("made-up", "GET", "platform.example")]


def _composed(monkeypatch):
    """The whole runtime over real modules and a database that holds nothing."""
    from test_runtime_composition import _EmptyDatabase

    lent = []
    build_lender = composition.job_lender

    def lender(*given):
        lent.append(given)
        return build_lender(*given)

    monkeypatch.setattr(composition, "job_lender", lender)
    modules = tuple(loader.find_modules())
    runtime = composition.build_runtime(composition.RuntimeNeeds(
        database=_EmptyDatabase(), registries=registries_at_start(modules), modules=modules,
        secrets=object(), models=SimpleNamespace(gateway=object()), policies=object(), moderation=object()))
    return runtime, lent


def test_each_composed_part_reaches_the_object_that_uses_it(monkeypatch) -> None:
    runtime, lent = _composed(monkeypatch)
    # A submitted reply is sent by the flow.
    assert runtime.inbox["drafts"]._flows is runtime.flow
    # Outside modules' jobs get the host and are lent their own adapters.
    assert runtime.jobs.parts["host"] is runtime.host
    assert len(lent) == 1 and lent[0][0] is runtime.registry
    assert all(len(words) == 2 for words in runtime.off.values())
    parts = commands._screen_parts(
        runtime, runtime.database, object(), None, None, None, None,
        commands.network_hook("https://a.example"))
    assert parts["flows"] is runtime.flow
    assert parts["draft_moderation"] is runtime.moderation["outgoing"]
    assert commands.network_services(runtime)["x.network"]["records"] is runtime.x.get("records")
    assert parts["alerts"] is not None and parts["subject_policies"] is not None


def test_work_binds_the_logs_organisation_and_trace_where_it_starts() -> None:
    from kazsocial.kernel.context import log_fields
    from kazsocial.modules.runtime.services.jobs import JobRunner

    ctx = _ctx()

    async def closed(_):
        return False

    async def scenario():
        await JobRunner._job(SimpleNamespace(_active=closed), ctx, None)
        return log_fields()

    found = run(scenario())
    assert found["tenant_id"] == str(ctx.tenant_id) and found["trace_id"] == ctx.trace_id


def test_x_is_connected_to_what_its_adapter_and_client_use(monkeypatch) -> None:
    runtime, _ = _composed(monkeypatch)
    network = runtime.registry.network("x.network").config
    assert network["api"] is runtime.x_client
    assert network["signin"] is runtime.x["accounts"] and callable(network["app_id"])
    assert network["activity"] is runtime.x["webhooks"] and network["auth"] is runtime.x["sign_in"]
    assert network["quota"] is not None
    client = runtime.x_client.config
    assert client["accounts"] is runtime.x["records"] and client["rate_limit"] is not None
    assert client["database"] is runtime.database
    # Words are counted as the draft's own network counts them.
    assert runtime.drafting._length == runtime.directory._length_of
    assert runtime.drafting._limit == runtime.directory._limit_of


def test_words_are_counted_in_the_networks_units_and_else_as_utf16() -> None:
    class _Counts:
        async def text_length(self, ctx, text):
            return 7

    class _Cannot:
        async def text_length(self, ctx, text):
            raise NotWired("made.up")

    for network, units in ((_Counts(), 7), (_Cannot(), 2)):
        desks = composition.DeskDirectory(
            None, _Accounts(), SimpleNamespace(network=lambda name: network), None, None)
        assert run(desks._length_of(_ctx(), "made-up", "ab")) == units


class _Accounts:
    async def get_account(self, ctx, account_id):
        return SimpleNamespace(id=account_id, network="made.up")


def test_signing_in_with_x_asks_to_reply_and_a_given_app_may_be_looked_up() -> None:
    from kazsocial.modules.networks.x.adapters.network import XNetwork
    from kazsocial.modules.networks.x.services.accounts import XAccountService

    asked = []

    class _Auth:
        async def oauth2_authorize(self, ctx, app_id, redirect_uri, scopes):
            asked.append((app_id, scopes))
            return SimpleNamespace(authorize_url="u", state="s", expires_at=None)

    service = XAccountService(_Auth(), None, None, None, None, None, None)
    app = uuid4()

    async def the_app(ctx):
        return app

    adapter = XNetwork({"signin": service, "app_id": the_app})
    run(adapter.start_connect(_ctx(), uuid4(), "https://a.example/back"))
    assert asked == [(app, frozenset({"tweet.write", "dm.read", "dm.write"}))]


def test_the_operators_x_app_is_recorded_for_the_sign_in() -> None:
    from kazsocial.modules.networks.x.ports import XApiPlan, XAppKind, XAppRecord
    from kazsocial.modules.networks.x.services.accounts import XAccountService

    saved = []

    class _Records:
        async def save_app(self, ctx, app):
            saved.append(app)

    app = XAppRecord(
        id=uuid4(), kind=XAppKind.OWN, name="made up", client_id="made-up", plan=XApiPlan.FREE,
        callback_urls=("https://a.example/v1/x-accounts/callback",))
    service = XAccountService(None, None, _Records(), None, None, None, None)
    assert run(service.register_own_app(_ctx(), app)) == app.id and saved == [app]


def test_a_drafted_reply_never_waits_in_memory_for_a_person() -> None:
    # A run that waited would be lost at a restart. The message is claimed again instead.
    from kazsocial.modules.agent.services.drafting import DraftingService

    asked = []

    class _Agent:
        async def run(self, ctx, request, *, may_wait=True):
            asked.append(may_wait)
            return SimpleNamespace(draft="made up")

    drafting = DraftingService(_Agent(), None)
    assert run(drafting._draft(_ctx(), None, "agent.draft.reply")) == "made up"
    assert asked == [False]


def test_each_webhook_delivery_has_its_own_trace() -> None:
    from kazsocial.kernel.context import log_fields
    from kazsocial.modules.runtime.services import webhooks

    async def resolve_state(kind, key):
        return uuid4(), True

    async def no_accounts(ctx, digest):
        return ()

    host = SimpleNamespace(
        _routes=SimpleNamespace(resolve_state=resolve_state),
        _conversations=SimpleNamespace(accounts_at_webhook=no_accounts))

    async def twice():
        traces = []
        for _ in range(2):
            await webhooks._open(host, "made-up")
            traces.append(log_fields()["trace_id"])
        return traces

    first, second = run(twice())
    assert first != second


def test_a_signed_in_x_account_gets_rules_that_wait_for_a_person() -> None:
    from kazsocial.modules.conversations.ports import AccountStatus

    account = SimpleNamespace(
        id=uuid4(), handle="made_up_desk", network="x.network", status=AccountStatus.CONNECTED)
    made, policies = [], []

    class _Store:
        async def accounts(self, ctx, workspace_id, network_id):
            return (account,)

    class _Policies:
        async def list_policies(self, ctx):
            return tuple(policies)

        async def save_policy(self, ctx, policy):
            policies.append(policy)

    class _Flows:
        async def flows(self, ctx):
            return tuple(made)

        async def create(self, ctx, flow):
            made.append(flow)

    runtime = SimpleNamespace(store=_Store(), flow=_Flows(), rules={"approvals": _Policies()})

    async def turned_on(*given):
        return None

    async def scenario(patch):
        patch.setattr(commands, "_turn_on", turned_on)
        await commands._add_account(
            {}, {"network": "x", "handle": "@Made_Up_Desk"}, None, None, lambda text: None,
            None, runtime, _ctx())

    with pytest.MonkeyPatch.context() as patch:
        run(scenario(patch))
    assert [(flow.action_id, flow.interaction_kind) for flow in made] == [
        ("flows.answer", "conversations.mention"), ("flows.answer", "conversations.public_reply"),
        ("flows.answer", "conversations.summon"),
        ("flows.send_private", "conversations.private_message")]
    assert [sorted(p.action_types) for p in policies] == [
        ["conversations.reply"], ["conversations.send_private"]]


def test_an_upgrade_starts_only_the_roles_that_run() -> None:
    root = Path(composition.__file__).parents[3]
    script = (root / "deploy" / "upgrade" / "upgrade.sh").read_text(encoding="utf-8")
    assert "for role in worker api; do" in script


def test_an_approval_opens_with_no_chat_app_and_sends_no_card() -> None:
    opened: list = []

    async def opener(ctx, proposed, draft_id, version, policy_id):
        opened.append((proposed.text, draft_id, version, policy_id))
        return "request-1"

    class _Journal:
        class _kill_switches:
            @staticmethod
            async def engaged_for(ctx, **about):
                return None

    directory = DeskDirectory(None, None, None, opener, None, effects=_Journal())
    interaction = SimpleNamespace(id=uuid4(), account_id=uuid4(), person_id=None)
    draft = SimpleNamespace(id=uuid4(), action="conversations.reply")
    version = SimpleNamespace(number=1, text="A made-up reply")
    policy = uuid4()
    found = run(directory.open_request(_ctx(), interaction, draft, version, None, policy))
    assert found == "request-1"
    assert opened == [("A made-up reply", draft.id, 1, policy)]
    assert run(directory.send_card(_ctx(), interaction, found, draft, version)) == ()
