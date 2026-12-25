"""The Personal path on the simulator. No live X, Telegram or model host.

A disposable pgvector Postgres 18 publishes its port on 127.0.0.1, unless
KAZSOCIAL_TEST_DATABASE names one. The model is a fake Ollama on 127.0.0.1.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.agent.services.drafting import DraftingService
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import Draft, DraftId, DraftState, DraftVersion, ProposedAction
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.effects.ports import EffectIntent, Reconciliation
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.adapters.postgres import PostgresCircuitStore, PostgresDecisionLog
from kazsocial.modules.moderation.ports import BotSignals
from kazsocial.modules.governor.ports import (
    CheckStep, Circuit, CircuitId, CircuitMode, CrisisLevel, CrisisMode, KillScope,
    Outcome as DecisionOutcome, UseKind,
)
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.moderation.adapters.classifiers import _QUESTIONS
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.networks.x.adapters.network import XNetwork
from kazsocial.modules.networks.x.adapters.simulator import FakeX
from kazsocial.modules.networks.x.ports import XAccountId, XPostRef
from kazsocial.modules.networks.x.services.mentions import XMentionService
from kazsocial.modules.networks.x.services.messages import XDirectMessageService
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from conftest import CheckedDrafts
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_CONTAINER = f"kazsocial-pg18-path-{uuid4().hex[:10]}"
_REF = "secret://00000000-0000-7000-8000-0000000000e1"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000e2"
_TENANT = "00000000-0000-7000-8000-0000000000c1"
_WORKSPACE = "00000000-0000-7000-8000-0000000000c2"


def _listen() -> SimpleNamespace:
    named = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    if named:
        return SimpleNamespace(admin=named, container=None, owned=False)
    password = "kazsocial-test-password"
    # A name of its own for each start: Docker may still be removing the last one.
    name = f"{_CONTAINER}-{uuid4().hex[:6]}"
    proc = subprocess.run(
        [
            "docker", "run", "-d", "--name", name, "--rm", "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or proc.stdout)[-500:])
    mapped = subprocess.run(
        ["docker", "port", name, "5432"], capture_output=True, text=True, check=False,
    )
    binding = mapped.stdout.strip().splitlines()[0]
    if not binding.startswith("127.0.0.1:"):
        raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
    port = binding.rsplit(":", 1)[1]
    admin = _conninfo("127.0.0.1", port, "postgres", "postgres", password)
    return SimpleNamespace(admin=admin, container=name, owned=True)


@pytest.fixture(scope="module")
def ready():
    from kazsocial import start

    target = _listen()
    database = run(_wait_and_create(target.admin))
    vault = MemoryVault({_REF: database})
    migrator_config = {"dsn_ref": _REF, "secrets": vault}
    from kazsocial.modules.storage.adapters.postgres import PostgresMigrator

    migrator = PostgresMigrator(migrator_config)
    try:
        started = run(start(migrator, migrator))
        app_password = "app-password-not-in-config"
        exists = run(migrator.fetch_text("select 1 from pg_roles where rolname = 'kazsocial_app'"))
        role = (
            f"alter role kazsocial_app password '{app_password}' nosuperuser nobypassrls"
            if exists == "1"
            else f"create role kazsocial_app login password '{app_password}' nosuperuser nobypassrls"
        )
        run(migrator.execute(role))
        run(migrator.execute("grant usage on schema public to kazsocial_app"))
        run(migrator.execute(
            "grant select, insert, update, delete on all tables in schema public to kazsocial_app"
        ))
        run(migrator.execute("grant execute on all functions in schema public to kazsocial_app"))
        vault._values[_APP_REF] = _as_role(database, "kazsocial_app", app_password)
        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        yield SimpleNamespace(migrator=migrator, started=started, app=app)
    finally:
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


async def answer_model(reader, writer) -> bytes | None:
    """One Ollama request answered: the content checks all "no", anything else a fixed text.

    Returns the request's body, or None for a content check.
    """
    head = await reader.readuntil(b"\r\n\r\n")
    length = next(
        int(line.split(b":", 1)[1]) for line in head.split(b"\r\n")
        if line.lower().startswith(b"content-length:"))
    asked = await reader.readexactly(length)
    names = [check.value for check in _QUESTIONS if f"{check.value}: ".encode() in asked]
    content = json.dumps(dict.fromkeys(names, "no")) if names else "A fixed local answer."
    body = json.dumps({"message": {"role": "assistant", "content": content}, "done": True}).encode()
    reply = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)
    writer.write(reply + body)
    await writer.drain()
    writer.close()
    return None if names else asked


class _Rules:
    """Empty subject, quota, moderation and blocklist answers. A gap is not an answer."""

    async def subject_policies(self, ctx):
        del ctx
        return ()

    async def bot_signals(self, ctx, account_id, external_user_id, interaction_id=None):
        del ctx, account_id, external_user_id, interaction_id
        return BotSignals()

    async def engagement_rules(self, ctx, account_id):
        del ctx, account_id

    async def escalations(self, ctx, state):
        del ctx, state
        return ()

    async def posting_caps(self, ctx, account_id):
        del ctx, account_id
        return None

    async def quiet_hours(self, ctx):
        del ctx
        return ()

    async def blackout_periods(self, ctx, since):
        del ctx, since
        return ()

    async def crisis_mode(self, ctx, workspace_id):
        del ctx
        return CrisisMode(workspace_id, CrisisLevel.NONE)

    async def policies(self, ctx, stage):
        del ctx, stage
        return ()

    async def match_blocklists(self, ctx, folded_text, external_user_id, domains):
        del ctx, folded_text, external_user_id, domains
        return ()

    async def blocklists(self, ctx):
        del ctx
        return ()

    async def results(self, ctx, subject_ref):
        del ctx, subject_ref
        return ()

    async def record_result(self, ctx, record):
        del ctx, record


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="personal", workspace_id=UUID(_WORKSPACE),
        permissions=frozenset({"behaviour.manage"}),
    )


def test_the_personal_path_on_the_simulator(ready: SimpleNamespace) -> None:
    """Poll once, draft through the fence, permit, publish, then refuse the negatives."""
    run(_path(ready))


async def _path(ready: SimpleNamespace) -> None:
    migrator = ready.migrator
    role = await migrator.fetch_text(
        "select case when rolsuper or rolbypassrls then 'bad' else 'ok' end "
        "from pg_roles where rolname = 'kazsocial_app'"
    )
    assert role == "ok"
    await migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'madeup', 'Made Up', 'وهمية', 'individual') on conflict (id) do nothing"
    )
    await migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    sqls: list[str] = []
    profiles = load_registered(ready.started.modules)
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules, ready.started.registries,
        _TENANT, sqls.append,
    )
    await migrator.execute(sqls[0])
    ctx = _ctx()
    setting = await ready.app.transaction(
        ctx, lambda session: session.fetch_value(
            "select kazsocial_tenant_setting_text(%s, 'governor.public_approval')", (ctx.tenant_id,),
        ),
    )
    assert setting == "none"

    seen: list[bytes] = []

    async def handle(reader, writer):
        seen.append(await reader.read(65536))
        body = b'{"message":{"role":"assistant","content":"A fixed local answer."},"done":true}'
        head = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)
        writer.write(head + body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        await _walk(ready, ctx, f"http://127.0.0.1:{port}", seen)
    finally:
        server.close()
        await server.wait_closed()


async def _walk(ready, ctx, base_url: str, seen: list[bytes]) -> None:
    config = {"database": ready.app}
    store = PostgresConversationStore(config, registries=ready.started.registries)
    journal = PostgresEffectJournal(config)
    flows = PostgresFlowStore(config)
    decisions = PostgresDecisionLog(config)
    circuits = PostgresCircuitStore(config)
    switches = PostgresKillSwitch(config)
    api = FakeX()
    network = XNetwork({
        "database": ready.app, "store": store, "api": api, "journal": journal, "flows": flows,
    })
    ollama = OllamaProvider({
        "base_url": base_url, "model": "local", "http": PinnedHttpClient(),
    })
    drafting = CheckedDrafts(DraftingService(None, ollama))  # type: ignore[arg-type]
    rules = _Rules()
    governor = Governor(
        circuits, decisions, switches, rules, None, store, network, rules,  # type: ignore[arg-type]
        ready.started.registries, ready.app,
    )
    effects = EffectService(journal, switches, None)  # type: ignore[arg-type]
    flow = FlowService(
        flows, store, ready.started.registries, governor, effects, network, drafting,
        modules=ready.started.modules,
    )
    mentions = XMentionService(api, None, None, None, None, None, None, store)  # type: ignore[arg-type]
    messages = XDirectMessageService(
        api, None, None, None, None, None, None, None, store,  # type: ignore[arg-type]
    )
    await api.sim_seed_account(ctx, "madeup")
    started = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, started.state, "sim")
    account_id = XAccountId(account.id)
    await flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer", approval=FlowApproval.AUTOMATIC,
        network_id="x.network",
    ))
    other = await api.sim_inject_post(ctx, "sam", "a post by someone else")
    await api.sim_inject_mention(
        ctx, account_id, "alice", "please answer this @madeup", in_reply_to=XPostRef(str(other.id)),
    )
    await api.sim_inject_mention(ctx, account_id, "beth", "hello @madeup")
    assert await mentions.poll(ctx, account_id) == 2
    assert await mentions.poll(ctx, account_id) == 0
    stored = await _value(ready, ctx, "select count(*) from conv_interactions")
    assert int(stored) == 2
    rows = await ready.app.transaction(
        ctx, lambda session: session.fetch_all(
            "select id, kind from conv_interactions order by external_id",
        ),
    )
    kinds = {row["kind"] for row in rows}
    assert kinds == {"conversations.mention", "conversations.summon"}
    for row in rows:
        assert await mentions.is_summon(ctx, row["id"]) is (row["kind"] == "conversations.summon")
        await flow.run(ctx, row["id"])
    assert len(await api.sim_published(ctx, account_id)) == 2
    assert b"<<<OUTSIDE" in seen[0]
    assert b"please answer this @madeup" in seen[0] or b"hello @madeup" in seen[0]
    answer = await _value(
        ready, ctx, "select text from conv_draft_versions where by_agent order by written_at limit 1",
    )
    assert answer == "A fixed local answer."
    slots = await _value(ready, ctx, "select count(*) from flow_answers")
    assert int(slots) == 2
    published = await _value(
        ready, ctx, "select count(*) from conv_publications where state = 'published'",
    )
    assert int(published) == 2
    with pytest.raises(PolicyRefused) as again:
        await flow.run(ctx, rows[0]["id"])
    assert again.value.policy_id == "x.floor.one_reply"
    assert len(await api.sim_published(ctx, account_id)) == 2

    await _refuses(
        ready, ctx, api, account, account_id, mentions, messages, flow, effects, network, switches,
        governor, circuits,
    )


async def _refuses(
    ready, ctx, api, account, account_id, mentions, messages, flow, effects, network, switches,
    governor, circuits,
):
    reaction = await _interaction(ready, ctx, account, "carol", "conversations.reaction", "r1", "hi")
    with pytest.raises(PolicyRefused) as engaged:
        await flow.run(ctx, reaction)
    assert engaged.value.policy_id == "x.floor.engaged_first"

    mention = await api.sim_inject_mention(ctx, account_id, "erin", "look @madeup")
    await mentions.poll(ctx, account_id)
    item = await _interaction_id(ready, ctx, str(mention.id))
    draft_id = await _draft(ready, ctx, account.id, item, "hello @stranger")
    with pytest.raises(PolicyRefused) as uninvited:
        await flow.reply_now(ctx, item, draft_id)
    assert uninvited.value.policy_id == "x.floor.no_uninvited_mention"

    await ready.app.transaction(
        ctx, lambda session: session.execute(
            "update x_account_details set automated_label = 'absent' where id = %s", (account.id,),
        ),
    )
    await ready.app.transaction(
        ctx, lambda session: session.execute(
            "insert into x_quota_ledger (id, tenant_id, x_account_id, endpoint, kind, "
            "window_start, window_end, used, quota, remaining) values "
            "(%s, %s, %s, 'post', 'post_cap', now() - interval '1 hour', now() + interval '1 hour', "
            "1, 1, 0)",
            (new_id(), ctx.tenant_id, account.id),
        ),
    )
    labelled = await api.sim_inject_mention(ctx, account_id, "fay", "label @madeup")
    await mentions.poll(ctx, account_id)
    labelled_id = await _interaction_id(ready, ctx, str(labelled.id))
    with pytest.raises(PolicyRefused) as label:
        await flow.run(ctx, labelled_id)
    assert label.value.policy_id == "x.floor.automated_label"
    await ready.app.transaction(
        ctx, lambda session: session.execute(
            "update x_account_details set automated_label = 'present' where id = %s", (account.id,),
        ),
    )
    quota_post = await api.sim_inject_mention(ctx, account_id, "gus", "quota @madeup")
    await mentions.poll(ctx, account_id)
    quota_id = await _interaction_id(ready, ctx, str(quota_post.id))
    with pytest.raises(PolicyRefused) as quota:
        await flow.run(ctx, quota_id)
    assert quota.value.policy_id == "x.floor.post_quota"
    await ready.app.transaction(
        ctx, lambda session: session.execute(
            "delete from x_quota_ledger where x_account_id = %s", (account.id,),
        ),
    )

    await switches.engage(ctx, KillScope.TENANT, "stop")
    try:
        stopped = await api.sim_inject_mention(ctx, account_id, "hal", "stop @madeup")
        await mentions.poll(ctx, account_id)
        stopped_id = await _interaction_id(ready, ctx, str(stopped.id))
        before = len(await api.sim_published(ctx, account_id))
        with pytest.raises(PolicyRefused) as stop:
            await flow.run(ctx, stopped_id)
        assert stop.value.policy_id == "stop_all"
        assert len(await api.sim_published(ctx, account_id)) == before
    finally:
        row = await ready.app.transaction(
            ctx, lambda session: session.fetch_one(
                "select id from kill_switches where engaged and scope = 'tenant'",
            ),
        )
        await switches.release(ctx, row["id"], "go")

    stranger = await _interaction(ready, ctx, account, "ivy", "conversations.mention", "ivy1", "not a dm")
    draft_id = await _draft(
        ready, ctx, account.id, stranger, "hello", action="conversations.send_private",
    )
    person = await _value(
        ready, ctx, "select person_id::text from conv_interactions where external_id = 'ivy1'",
    )
    with pytest.raises(PolicyRefused) as private:
        await flow.send_private(ctx, account.id, UUID(person), draft_id)
    assert private.value.policy_id == "x.floor.private_after_contact"

    # An earlier private message is no permission for a later one: the message
    # being answered must itself be private. Each one is answered once.
    wrote = await api.sim_inject_dm(ctx, account_id, "nora", "a private question")
    assert await messages_polled(messages, ctx, account_id) == 1
    wrote_id = await _interaction_id(ready, ctx, str(wrote.id))
    nora = UUID(await _value(
        ready, ctx, "select person_id::text from conv_interactions where external_id = %s",
        (str(wrote.id),),
    ))
    later = await api.sim_inject_mention(ctx, account_id, "nora", "a public note @madeup")
    await mentions.poll(ctx, account_id)
    later_id = await _interaction_id(ready, ctx, str(later.id))
    assert await _value(
        ready, ctx, "select person_id::text from conv_interactions where external_id = %s",
        (str(later.id),),
    ) == str(nora)
    follow_up = await _draft(
        ready, ctx, account.id, later_id, "one more thing", action="conversations.send_private",
    )
    with pytest.raises(PolicyRefused) as ended:
        await flow.send_private(ctx, account.id, nora, follow_up)
    assert ended.value.policy_id == "x.floor.private_after_contact"
    answer = await _draft(
        ready, ctx, account.id, wrote_id, "a private answer", action="conversations.send_private",
    )
    assert (await flow.send_private(ctx, account.id, nora, answer)).outcome is Outcome.DONE
    again = await _draft(
        ready, ctx, account.id, wrote_id, "a second answer", action="conversations.send_private",
    )
    with pytest.raises(PolicyRefused):
        await flow.send_private(ctx, account.id, nora, again)

    injected = []
    for word, handle in (("stop", "jade"), ("إيقاف", "kira")):
        injected.append(await api.sim_inject_dm(ctx, account_id, handle, word))
    assert await messages_polled(messages, ctx, account_id) == 2
    for event in injected:
        item = await _interaction_id(ready, ctx, str(event.id))
        draft_id = await _draft(
            ready, ctx, account.id, item, "another note",
            action="conversations.send_private",
        )
        person = await _value(
            ready, ctx,
            "select person_id::text from conv_interactions where external_id = %s",
            (str(event.id),),
        )
        with pytest.raises(PolicyRefused) as opted:
            await flow.send_private(ctx, account.id, UUID(person), draft_id)
        assert opted.value.policy_id == "conversations.floor.private_opt_out"

    await api.sim_fail_next(ctx, "reply", __import__(
        "kazsocial.modules.networks.x.ports", fromlist=["XSimFault"],
    ).XSimFault.TIMEOUT_AFTER_SEND)
    timed = await api.sim_inject_mention(ctx, account_id, "leo", "timeout @madeup")
    await mentions.poll(ctx, account_id)
    timed_id = await _interaction_id(ready, ctx, str(timed.id))
    before = len(await api.sim_published(ctx, account_id))
    await flow.run(ctx, timed_id)
    assert len(await api.sim_published(ctx, account_id)) == before + 1
    effect = await _value(
        ready, ctx,
        "select effect_id::text from conv_publications where state = 'outcome_unknown' "
        "order by created_at desc limit 1",
    )
    status = await _value(
        ready, ctx, f"select status from effect_journal where id = '{effect}'",
    )
    assert status == "unknown"
    intent = EffectIntent(
        kind="conversations.reply", target=str(account.id),
        idempotency_key=f"conversations.reply:{timed_id}:1",
        request_digest="again", summary="retry", network="x.network",
        interaction_id=timed_id, draft_version=1,
    )

    async def boom(_record):
        raise AssertionError("an unknown outcome was retried")

    from kazsocial.kernel.permit import Permit

    issue_time = datetime.now(timezone.utc)
    permit = Permit(
        id=new_id(), tenant_id=ctx.tenant_id, action="conversations.reply",
        network="x.network", account=str(account.id), decision_id=new_id(),
        issued_at=issue_time, expires_at=issue_time + timedelta(seconds=20),
        interaction_id=str(timed_id), draft_version=1, content_digest="again",
    )
    result = await effects.perform(ctx, intent, boom, autonomous=True, permit=permit)
    assert result.outcome is Outcome.UNKNOWN
    assert len(await api.sim_published(ctx, account_id)) == before + 1

    async def check(record):
        found = await network.reconcile(ctx, account.id, record.id)
        return Reconciliation(
            happened=found.outcome is Outcome.DONE, checked_by="simulator",
            external_id=found.external_id,
        )

    assert await effects.reconcile_unknown(ctx, {"conversations.reply": check}) >= 1
    settled = await _value(
        ready, ctx, f"select status from effect_journal where id = '{effect}'",
    )
    assert settled == "reconciled_done"

    quote = await _value(ready, ctx, "select kazsocial_action_is_public(%s)", ("x.quote",))
    image = await _value(ready, ctx, "select kazsocial_action_is_public(%s)", ("instagram.publish.image",))
    private_flag = await _value(
        ready, ctx, "select kazsocial_action_is_public(%s)", ("conversations.send_private",),
    )
    assert quote is True
    assert image is True
    assert private_flag is False
    await _circuits(ready, ctx, governor, circuits, api, mentions, account, account_id)

    await migrator_other(ready, ctx)
    hidden = await _value(
        ready, ctx, "select count(*) from conv_interactions where external_id = 'other-org'",
    )
    assert int(hidden) == 0


async def _circuits(ready, ctx, governor, circuits, api, mentions, account, account_id) -> None:
    """Allowlist and the closed default are rows. A missing default refuses."""
    listed = await api.sim_inject_mention(ctx, account_id, "ned", "circuit @madeup")
    await mentions.poll(ctx, account_id)
    listed_id = await _interaction_id(ready, ctx, str(listed.id))
    named = UUID(str(await _value(
        ready, ctx, "select person_id::text from conv_interactions where id = %s", (listed_id,),
    )))
    await circuits.save_circuit(ctx, Circuit(
        id=CircuitId(new_id()), account_id=account.id, use=UseKind.MENTION,
        mode=CircuitMode.ALLOWLIST, allowed_people=(named,),
    ))
    proposed = ProposedAction(
        action="conversations.reply", account_id=account.id, interaction_id=listed_id,
        person_id=named, text="hello",
    )
    allowed = await governor.decide(ctx, proposed, UseKind.MENTION)
    assert allowed.outcome is DecisionOutcome.ALLOW
    await _interaction(ready, ctx, account, "opal", "conversations.mention", "opal1", "hi")
    other = UUID(str(await _value(
        ready, ctx, "select person_id::text from conv_interactions where external_id = 'opal1'",
    )))
    outsider = ProposedAction(
        action="conversations.reply", account_id=account.id, interaction_id=listed_id,
        person_id=other, text="hello",
    )
    refused = await governor.decide(ctx, outsider, UseKind.MENTION)
    assert refused.outcome is DecisionOutcome.DENY
    assert refused.step is CheckStep.CIRCUIT
    assert refused.reason is not None and refused.reason.en == "This person is outside the circuit."

    await _sql(ready, ctx, "delete from governor_circuits where account_id = %s", (account.id,))
    await _sql(
        ready, ctx,
        "update tenant_settings set value = %s::jsonb where tenant_id = %s and key = %s",
        ('"closed"', ctx.tenant_id, "governor.circuit.default"),
    )
    closed = await governor.decide(ctx, proposed, UseKind.MENTION)
    assert closed.step is CheckStep.CIRCUIT
    assert closed.reason is not None and closed.reason.en == "This person is outside the circuit."
    # A member of the organisation now: the database is asked, not the context.
    user, asker = new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'asker-{user}@personal.test', 'asker-{user}@personal.test', 'Asker')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{asker}', '{ctx.tenant_id}', '{user}', 'active', 'Asker')"
    )
    member = replace(ctx, actor=Actor(ActorKind.MEMBER, asker))
    opened = await governor.decide(member, proposed, UseKind.MENTION)
    assert opened.outcome is DecisionOutcome.ALLOW

    await _sql(
        ready, ctx, "delete from tenant_settings where tenant_id = %s and key = %s",
        (ctx.tenant_id, "governor.circuit.default"),
    )
    missing = await governor.decide(ctx, proposed, UseKind.MENTION)
    assert missing.reason is not None and missing.reason.en == "The circuit default is not set."


async def _sql(ready, ctx, sql: str, params) -> None:
    await ready.app.transaction(ctx, lambda session: session.execute(sql, params))


async def messages_polled(messages, ctx, account_id) -> int:
    return await messages.poll(ctx, account_id)


async def _value(ready, ctx, sql: str, params=()):
    return await ready.app.transaction(ctx, lambda session: session.fetch_value(sql, params))


async def _interaction(ready, ctx, account, handle: str, kind: str, external: str, text: str):
    from kazsocial.modules.conversations.ports import (
        IntakeCursor, IntakeReceive, Interaction, InteractionId, NetworkPerson, Visibility,
    )

    now = datetime.now(timezone.utc)
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    person = await store.upsert_person(ctx, NetworkPerson(
        id=new_id(), account_id=account.id, network=account.network, external_user_id=external,
        handle=handle, first_seen=now, last_seen=now,
    ))
    item = Interaction(
        id=InteractionId(new_id()), account_id=account.id, network=account.network, kind=kind,
        external_id=external, visibility=Visibility.PUBLIC, occurred_at=now, received_at=now,
        person_id=person, text=text,
    )
    cursor = IntakeCursor(
        id=new_id(), account_id=account.id, stream=f"extra-{external}",
        receive_via=IntakeReceive.POLLING, cursor=external, last_polled_at=now,
    )
    await store.advance_intake(ctx, cursor, (item,))
    return item.id


async def _interaction_id(ready, ctx, external: str):
    found = await _value(
        ready, ctx, "select id::text from conv_interactions where external_id = %s", (external,),
    )
    return UUID(str(found))


async def _draft(
    ready, ctx, account_id, interaction_id, text: str, action: str = "conversations.reply",
):
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    draft = Draft(
        id=DraftId(new_id()), account_id=account_id, action=action,
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction_id,
    )
    version = DraftVersion(
        id=new_id(), draft_id=draft.id, number=1, text=text, language="en", written_at=now,
        by_agent=False,
    )
    await store.create_draft(ctx, draft, version)
    return draft.id


async def migrator_other(ready, ctx) -> None:
    del ctx
    other = "00000000-0000-7000-8000-0000000000c9"
    workspace = "00000000-0000-7000-8000-0000000000ca"
    account = "00000000-0000-7000-8000-0000000000cb"
    person = "00000000-0000-7000-8000-0000000000cc"
    interaction = "00000000-0000-7000-8000-0000000000cd"
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{other}', 'otherorg', 'Other', 'أخرى') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{other}', 'other', 'Other', 'أخرى') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle, "
        f"connected_at) values ('{account}', '{other}', '{workspace}', 'x.network', 'other-user', "
        "'other', now()) on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle, "
        f"first_seen, last_seen) values ('{person}', '{other}', '{account}', 'x.network', "
        "'other-person', 'opal', now(), now()) on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id, "
        f"visibility, occurred_at, received_at, person_id, text) values ('{interaction}', '{other}', "
        f"'{account}', 'x.network', 'conversations.mention', 'other-org', 'public', now(), now(), "
        f"'{person}', 'hidden') on conflict (id) do nothing"
    )
