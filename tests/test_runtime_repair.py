"""The eight critical runtime repairs from the second outside review.

Each test states the failure the review names. A race uses two Postgres
connections and a lock so the two operations overlap, and exactly one wins.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    KillSwitchEngaged, PolicyRefused, RefusedBeforeEffect, not_wired,
)
from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    Conversation,
    ConversationId,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    FetchResult,
    FloorVerdict,
    IntakeCursor,
    IntakeReceive,
    Interaction,
    InteractionId,
    NetworkCapabilities,
    NetworkId,
    NetworkPerson,
    NetworkPersonId,
    ProposedAction,
    ReceivedInteraction,
    ReplyWindow,
    Visibility,
)
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.effects.ports import EffectStatus
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
from kazsocial.modules.flows.ports import (
    AskKind, Flow, FlowAnswer, FlowApproval, FlowId, FlowRun, FlowRunId, FlowRunStatus, FlowStatus,
)
from kazsocial.modules.flows.services.loop import FlowService, SendRecord
from kazsocial.modules.governor.ports import ApprovalPolicyId
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.adapters.postgres import PostgresCircuitStore, PostgresDecisionLog
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from test_personal_path import _Rules
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create
from test_start import run as _run


class _Admin:
    """The migrator's execute and fetch_text over one connection per event loop.

    ``PostgresMigrator`` opens a connection for every call, and this file makes
    thousands of calls, which exhausts the machine's ports. One connection per
    running loop is kept and closed when that loop's run ends. Everything else
    (apply, verify, pending) still goes to the real migrator.
    """

    def __init__(self) -> None:
        self.migrator = None
        self._loop = None
        self._conn = None
        self._lock = None

    def __getattr__(self, name):
        return getattr(self.migrator, name)

    async def _connection(self):
        from kazsocial.modules.storage.adapters.postgres import _open

        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            # A new loop: the old loop's connection cannot be used here.
            self._loop, self._conn, self._lock = loop, None, asyncio.Lock()
        if self._conn is None or self._conn.closed:
            self._conn = await _open(self.migrator.config)
            await self._conn.set_autocommit(True)
        return self._conn

    async def execute(self, sql: str) -> None:
        from kazsocial.modules.storage.adapters.postgres import sql_statements

        conn = await self._connection()
        async with self._lock:
            for statement in sql_statements(sql):
                await conn.execute(statement)

    async def fetch_text(self, sql: str) -> str:
        conn = await self._connection()
        async with self._lock:
            cur = await conn.execute(sql)
            row = await cur.fetchone()
        if not row:
            return ""
        value = next(iter(row.values()))
        if value is True:
            return "t"
        if value is False:
            return "f"
        if value is None:
            return ""
        return str(value)

    async def close(self) -> None:
        conn, self._conn = self._conn, None
        self._loop = None
        if conn is not None and not conn.closed:
            await conn.close()


_ADMIN = _Admin()


def run(coro):
    """Run *coro* on a usable loop, and close the administrator connection after it."""

    async def closing():
        try:
            return await coro
        finally:
            await _ADMIN.close()

    return _run(closing())

_CONTAINER = f"kazsocial-pg18-repair-{uuid4().hex[:10]}"
_REF = "secret://00000000-0000-7000-8000-0000000000f1"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000f2"
_TENANT = "00000000-0000-7000-8000-0000000000d1"
_WORKSPACE = "00000000-0000-7000-8000-0000000000d2"
_OPT_TENANT = "00000000-0000-7000-8000-0000000000d3"
_OPT_WORKSPACE = "00000000-0000-7000-8000-0000000000d4"
_RACE_TENANT = "00000000-0000-7000-8000-0000000000e1"
_RACE_WORKSPACE = "00000000-0000-7000-8000-0000000000e2"
_DELIVERY_LOCK = 14001403
_CARD_TENANT = "00000000-0000-7000-8000-0000000000e5"
_CARD_WORKSPACE = "00000000-0000-7000-8000-0000000000e6"
_POLICY_TENANT = "00000000-0000-7000-8000-0000000000f3"
_POLICY_WORKSPACE = "00000000-0000-7000-8000-0000000000f4"
_POLICY_OTHER_WORKSPACE = "00000000-0000-7000-8000-0000000000f5"
_DESK_TENANT = "00000000-0000-7000-8000-0000000000f6"
_DESK_WORKSPACE = "00000000-0000-7000-8000-0000000000f7"
_LINK_TENANT = "00000000-0000-7000-8000-0000000000f8"
_LINK_WORKSPACE = "00000000-0000-7000-8000-0000000000f9"
_OUTCOME_TENANT = "00000000-0000-7000-8000-0000000001a1"
_OUTCOME_WORKSPACE = "00000000-0000-7000-8000-0000000001a2"
_RESUME_TENANT = "00000000-0000-7000-8000-0000000001b1"
_RESUME_WORKSPACE = "00000000-0000-7000-8000-0000000001b2"
_RESUME_LOCK = 14001413
_SKIP_TENANT = "00000000-0000-7000-8000-0000000001d1"
_SKIP_WORKSPACE = "00000000-0000-7000-8000-0000000001d2"
_SKIP_RACE_TENANT = "00000000-0000-7000-8000-0000000001c3"
_SKIP_RACE_WORKSPACE = "00000000-0000-7000-8000-0000000001c4"
_CURSOR_LOCK = 14001415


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
    from kazsocial.modules.storage.adapters.postgres import PostgresMigrator

    target = _listen()
    database = run(_wait_and_create(target.admin))
    vault = MemoryVault({_REF: database})
    migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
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
        _ADMIN.migrator = migrator
        yield SimpleNamespace(migrator=_ADMIN, started=started, app=app, vault=vault)
    finally:
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="repair", workspace_id=UUID(_WORKSPACE),
    )


async def _work(ctx, host, flows) -> int:
    """One real worker pass for this organisation, as the runtime runs it."""
    from kazsocial.modules.runtime.services.worker import RuntimeWorker

    worker = RuntimeWorker(host, flows, organisations=(ctx,))
    done = await worker.pass_once()
    # Unsettled sends are asked about beside the units; see them answered too.
    await worker.reconciled()
    return done


class _Registry:
    def __init__(self, adapter) -> None:
        self._adapter = adapter

    def intake(self, network_id: str) -> str:
        del network_id
        return "polling"

    def network(self, network_id: str):
        del network_id
        return self._adapter

    def binding(self, network_id: str, action: str) -> tuple[str, str]:
        del network_id
        if action == "conversations.reply":
            return "reply", "in_reply_to"
        raise PolicyRefused(
            "This network does not declare that action.", policy_id="runtime.dispatch",
        )


class _Poll:
    def __init__(self, items) -> None:
        self.items = items
        self.calls = 0

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        self.calls += 1
        return FetchResult(interactions=tuple(self.items), cursor="cursor-1")


class _Flows:
    def __init__(self) -> None:
        self.ran: list = []

    async def run(self, ctx, interaction_id):
        del ctx
        self.ran.append(interaction_id)
        return interaction_id


def test_intake_keeps_an_opt_out_and_does_not_process_it(ready: SimpleNamespace) -> None:
    """A later message must not clear never_reply, a group, or a restriction.

    The review's failure: intake builds a person with empty tags and
    restricted false, and the upsert replaces the stored row. The next
    message, including a duplicate, is then processed.
    """
    run(_opt_out(ready))


async def _opt_out(ready: SimpleNamespace) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_OPT_TENANT}', 'optout', 'Opt', 'إيقاف', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_OPT_WORKSPACE}', '{_OPT_TENANT}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, _OPT_TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_OPT_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="opt-out", workspace_id=UUID(_OPT_WORKSPACE),
    )
    store = PostgresConversationStore(
        {"database": ready.app}, registries=ready.started.registries,
    )
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-1", handle="madeup",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account, network=NetworkId("x.network"),
        external_user_id="person-1", handle="ada", first_seen=now, last_seen=now,
        tags=("never_reply", "press"), restricted=True,
        subject_key_hash=b"consent-digest",
    ))
    item = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id="acct-1",
        kind="conversations.mention", external_id="post-1", external_user_id="person-1",
        occurred_at=now, visibility=Visibility.PUBLIC, text="hello again",
        handle="ada-new", display_name="Ada", language="ar",
    )
    flows = _Flows()
    host = Host(_Registry(_Poll((item,))), store, flows)
    assert await host.poll(ctx, account) == 0
    assert await host.poll(ctx, account) == 0
    person = await _person(ready, ctx)
    assert "never_reply" in person["tags"]
    assert "press" in person["tags"]
    assert person["restricted"] is True
    assert bytes(person["subject_key_hash"]) == b"consent-digest"
    assert person["handle"] == "ada-new"
    assert person["display_name"] == "Ada"
    assert flows.ran == []


async def _person(ready, ctx) -> dict:
    async def work(session):
        return await session.fetch_one(
            "select tags, restricted, subject_key_hash, handle, display_name "
            "from conv_people where external_user_id = %s",
            ("person-1",),
        )

    return await ready.app.transaction(ctx, work)


def test_an_approval_of_one_draft_does_not_send_another(ready: SimpleNamespace) -> None:
    """Approving draft A must not authorise draft B on the same interaction.

    The review's failure: the governor looks up the approval by interaction
    id, and the SQL only checks that A's own draft is still live. ``reply_now``
    with B then sends B's text.
    """
    run(_different_draft(ready))


class _Sender:
    """A network that allows every declared floor and records each reply."""

    def __init__(self, floors: tuple[str, ...], claimed) -> None:
        self._floors = floors
        self._claimed = claimed
        self.sent: list[str] = []
        self.claimed_before_send: list[bool] = []

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.claimed_before_send.append(await self._claimed())
        self.sent.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="sent-1")


async def _different_draft(ready: SimpleNamespace) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'repair', 'Repair', 'إصلاح', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules, ready.started.registries,
        _TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = _ctx()
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_WORKSPACE)),
        network=NetworkId("x.network"), external_id="acct-bind", handle="repair",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id="person-bind", handle="nina", first_seen=now, last_seen=now,
    ))
    interaction_id = InteractionId(new_id())
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_id, account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id="post-bind", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    ),))
    text_a = "Approved wording A."
    text_b = "Different wording B."
    draft_a = await _draft(store, ctx, account_id, interaction_id, text_a, now)
    draft_b = await _draft(store, ctx, account_id, interaction_id, text_b, now)
    member = await _reviewer(ready)
    policy = new_id()
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver) "
        f"values ('{policy}', '{_TENANT}', 'conversations.reply', 1, 0, false)"
    )
    floors = tuple(
        entry.id for entry in ready.started.registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    async def _claimed() -> bool:
        state = await ready.migrator.fetch_text(
            "select case when claimed_at is null then 'open' else 'claimed' end "
            f"from approval_requests where id = '{request}'"
        )
        return state == "claimed"

    sender = _Sender(floors, _claimed)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, sender, _Rules(), ready.started.registries, ready.app,
    )
    request = await governor._open_request(ctx, ProposedAction(
        action="conversations.reply", account_id=account_id, interaction_id=interaction_id,
        person_id=person_id, text=text_a,
    ), draft_a, 1)
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_TENANT}', '{request}', '{member}', 'approve', 'desk')"
    )
    status = await ready.migrator.fetch_text(
        f"select status from approval_requests where id = '{request}'"
    )
    assert status == "approved"
    flows = FlowService(
        PostgresFlowStore(config), store, ready.started.registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        sender, modules=ready.started.modules,
    )
    with pytest.raises(PolicyRefused):
        await flows.reply_now(ctx, interaction_id, draft_b)
    assert sender.sent == []
    assert await ready.migrator.fetch_text(
        f"select case when claimed_at is null then 'open' else 'claimed' end "
        f"from approval_requests where id = '{request}'"
    ) == "open"
    result = await flows.reply_now(ctx, interaction_id, draft_a)
    assert sender.sent == [text_a]
    assert sender.claimed_before_send == [True]
    assert result.outcome is Outcome.DONE
    assert await ready.migrator.fetch_text(
        f"select case when claimed_at is null then 'open' else 'claimed' end "
        f"from approval_requests where id = '{request}'"
    ) == "claimed"
    with pytest.raises(PolicyRefused):
        await flows.reply_now(ctx, interaction_id, draft_a)
    assert sender.sent == [text_a]


async def _draft(
    store, ctx, account_id, interaction_id, text: str, now: datetime,
    action: str = "conversations.reply",
) -> DraftId:
    draft_id = DraftId(new_id())
    await store.create_draft(ctx, Draft(
        id=draft_id, account_id=account_id, action=action,
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction_id,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text=text, language="en", written_at=now,
        by_agent=True,
    ))
    return draft_id


async def _reviewer(ready, tenant: str = _TENANT, label: str = "bind") -> UUID:
    user, member, role, perm, grant = new_id(), new_id(), new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'reviewer-{label}-{tenant}@repair.test', "
        f"'reviewer-{label}-{tenant}@repair.test', 'Reviewer')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'Reviewer')"
    )
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'reviewer-{label}', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{perm}', '{tenant}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{grant}', '{tenant}', '{member}', '{role}', 'tenant')"
    )
    return member


def test_two_deliveries_of_one_interaction_send_once(ready: SimpleNamespace) -> None:
    """Two workers, two versions, one interaction. Exactly one reply leaves.

    The review's failure: each version builds its own journal key, both see a
    pending row, and both call the network. The answer slot is taken after
    that call. The two deliveries run on two connections. The first send holds
    an advisory lock until the other delivery has finished, so the overlap is
    forced.
    """
    run(_one_send(ready))


def test_a_missing_binding_is_a_refusal_not_an_unknown_effect(ready: SimpleNamespace) -> None:
    """A network with no action binding does not open a journal or a publication.

    The review's failure: the lookup runs after the pending publication, inside
    the handler that turns every exception into an unknown effect. Nothing was
    sent. Two deliveries overlap, and neither writes that unknown row.
    """
    run(_missing_binding_refuses(ready))


def test_a_binding_to_an_unusable_method_is_refused_before_any_effect(
    ready: SimpleNamespace,
) -> None:
    """A method that is not callable, not async or not wired is a refusal, not unknown."""
    run(_unusable_bindings_refuse(ready))


class _OddAdapter:
    """An adapter whose ``reply`` is whatever the test sets, bound as in_reply_to."""

    def __init__(self, reply) -> None:
        self.reply = reply

    def network(self, network_id: str):
        del network_id
        return self

    def binding(self, network_id: str, action: str) -> tuple[str, str]:
        del network_id, action
        return "reply", "in_reply_to"


async def _stub_reply(ctx, permit, account_id, in_reply_to, content):
    """A method that declares itself unwired, as the module stubs do."""
    del ctx, permit, account_id, in_reply_to, content
    not_wired("madeup.stub")


async def _unusable_bindings_refuse(ready: SimpleNamespace) -> None:
    def sync_reply(ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to, content
        return None

    for label, reply in (
        ("not-callable", "not a method"), ("not-async", sync_reply), ("not-wired", _stub_reply),
    ):
        world = await _delivery_world(ready, label, hold=False)
        world.flows._adapters = _OddAdapter(reply)
        result = await world.flows._send(
            world.ctx, world.interaction, world.draft, world.version, None,
            "flows.answer", "conversations.reply",
        )
        assert result[1].outcome is Outcome.REFUSED, label
        assert await _nothing_written(ready, world) is True, label


async def _nothing_written(ready: SimpleNamespace, world) -> bool:
    """No journal row, no answer slot and no publication for this account."""
    for table, column in (
        ("effect_journal", "target"), ("flow_answers", "account_id"),
        ("conv_publications", "account_id"),
    ):
        count = await ready.migrator.fetch_text(
            f"select count(*)::text from {table} "
            f"where tenant_id = '{_RACE_TENANT}' and {column} = '{world.account_id}'"
        )
        if count != "0":
            return False
    return True


def test_a_stale_delivery_is_reconciled_and_not_sent(ready: SimpleNamespace) -> None:
    """A pending journal row left by a dead worker is not sent again.

    The review's failure: the next attempt sees ``pending`` and calls the
    network. It must reconcile that row first, and this attempt must not send.
    """
    run(_stale_delivery(ready))


class _RacingSender:
    """Records replies. The first reply holds a Postgres advisory lock until released."""

    def __init__(self, floors: tuple[str, ...], dsn: str, *, hold: bool = True) -> None:
        self._floors = floors
        self._dsn = dsn
        self._hold = hold
        self.sent: list[str] = []
        self.reconciled: list = []
        self.in_send = asyncio.Event()
        self.release = asyncio.Event()
        self._conn = None

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.sent.append(content.text)
        if self._hold and len(self.sent) == 1 and self._conn is None:
            import psycopg

            self._conn = await psycopg.AsyncConnection.connect(self._dsn, autocommit=True)
            await self._conn.execute(f"select pg_advisory_lock({_DELIVERY_LOCK})")
            self.in_send.set()
            await self.release.wait()
            await self._conn.execute(f"select pg_advisory_unlock({_DELIVERY_LOCK})")
            await self._conn.close()
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="sent-once")

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id
        self.reconciled.append(effect_id)
        return EffectResult(Outcome.REFUSED, effect_id, detail="The network has no such send.")


async def _one_send(ready: SimpleNamespace) -> None:
    world = await _delivery_world(ready, "race")
    sender = world.sender
    flows = world.flows
    version_a = world.version
    version_b = DraftVersion(
        id=new_id(), draft_id=world.draft.id, number=2, text="Second wording.",
        language="en", written_at=world.now, by_agent=True,
    )
    barrier = asyncio.Barrier(2)

    async def deliver(version):
        await barrier.wait()
        try:
            return await flows._send(
                world.ctx, world.interaction, world.draft, version, None,
                "flows.answer", "conversations.reply",
            )
        except Exception as exc:
            return exc

    first = asyncio.create_task(deliver(version_a))
    second = asyncio.create_task(deliver(version_b))
    try:
        await _wait_for_overlap(sender, first, second)
        if sender.in_send.is_set():
            import psycopg

            conn = await psycopg.AsyncConnection.connect(sender._dsn, autocommit=True)
            try:
                got = (await (await conn.execute(
                    f"select pg_try_advisory_lock({_DELIVERY_LOCK})"
                )).fetchone())[0]
                assert got is False
            finally:
                await conn.close()
    finally:
        sender.release.set()
        await asyncio.gather(first, second)
    assert sender.sent == [version_a.text] or sender.sent == [version_b.text]
    assert sender.reconciled == []


class _UnboundNetwork:
    """The starter's shape: the registry has the adapter and no action binding."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def network(self, network_id: str):
        self.calls.append(f"network:{network_id}")
        return self

    def binding(self, network_id: str, action: str):
        del network_id, action
        self.calls.append("binding")
        raise PolicyRefused(
            "This network does not declare that action. هذه الشبكة لا تعلن هذا الإجراء.",
            policy_id="runtime.dispatch",
        )

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to, content
        self.calls.append("reply")
        return EffectResult(Outcome.DONE, new_id(), external_id="should-not-send")


async def _missing_binding_refuses(ready: SimpleNamespace) -> None:
    world = await _delivery_world(ready, "nobind", hold=False)
    unbound = _UnboundNetwork()
    world.flows._adapters = unbound
    barrier = asyncio.Barrier(2)

    async def deliver():
        await barrier.wait()
        return await world.flows._send(
            world.ctx, world.interaction, world.draft, world.version, None,
            "flows.answer", "conversations.reply",
        )

    first, second = await asyncio.gather(
        deliver(), deliver(), return_exceptions=True,
    )
    for result in (first, second):
        assert not isinstance(result, Exception)
        assert result[1].outcome is Outcome.REFUSED
    assert "reply" not in unbound.calls
    unknown = await ready.migrator.fetch_text(
        "select count(*) from effect_journal "
        f"where tenant_id = '{_RACE_TENANT}' and status = 'unknown' "
        f"and target = '{world.account_id}'"
    )
    pending = await ready.migrator.fetch_text(
        "select count(*) from conv_publications "
        f"where tenant_id = '{_RACE_TENANT}' and account_id = '{world.account_id}' "
        "and state = 'pending'"
    )
    assert unknown == "0"
    assert pending == "0"


async def _stale_delivery(ready: SimpleNamespace) -> None:
    world = await _delivery_world(ready, "stale", hold=False)
    effect = new_id()
    key = f"conversations.reply:{world.interaction.id}:{world.version.number}"
    post_key = hashlib.sha256(
        f"{world.account_id}:{world.interaction.external_id}".encode()
    ).hexdigest()
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, workspace_id, kind, target, "
        "idempotency_key, request_digest, status, summary, created_at) values ("
        f"'{effect}', '{_RACE_TENANT}', '{_RACE_WORKSPACE}', 'conversations.reply', "
        f"'{world.account_id}', '{key}', 'digest', 'pending', 'stale', "
        "now() - interval '2 minutes')"
    )
    await ready.migrator.execute(
        "insert into flow_answers (id, tenant_id, account_id, post_key) values ("
        f"'{new_id()}', '{_RACE_TENANT}', '{world.account_id}', '{post_key}')"
    )
    try:
        await world.flows._send(
            world.ctx, world.interaction, world.draft, world.version, None,
            "flows.answer", "conversations.reply",
        )
    except Exception:
        pass
    assert world.sender.sent == []
    assert world.sender.reconciled == [effect]
    status = await ready.migrator.fetch_text(
        f"select status from effect_journal where id = '{effect}'"
    )
    assert status == "reconciled_absent"
    again = DraftVersion(
        id=new_id(), draft_id=world.draft.id, number=2, text="After the check.",
        language="en", written_at=world.now, by_agent=True,
    )
    # The governor reads the agent's mark from the stored version.
    await world.flows._conversations.add_version(world.ctx, again)
    await world.flows._send(
        world.ctx, world.interaction, world.draft, again, None,
        "flows.answer", "conversations.reply",
    )
    assert world.sender.sent == ["After the check."]


def test_a_removed_network_does_not_take_in_or_draft(ready: SimpleNamespace) -> None:
    """Removing the network module stops intake. The connection row can stay.

    The review's failure: the host still polls, stores the interaction and
    runs the flow after the module is off.
    """
    run(_removed_network(ready))


def test_a_disconnected_account_is_not_polled(ready: SimpleNamespace) -> None:
    """An account that is not connected is not read and not drafted."""
    run(_disconnected_account(ready))


def test_a_disabled_connection_does_not_issue_or_verify(ready: SimpleNamespace) -> None:
    """A staff connection that is disabled does not mint a code or verify a webhook.

    The review's failure: the desk still redeems and verifies after the
    connection is disabled, and after the channel is removed.
    """
    run(_disabled_connection(ready))


def test_a_reply_option_that_is_off_does_not_send(ready: SimpleNamespace) -> None:
    """The network stays on. The reply option is off. Nothing is sent.

    The check runs again at the send, not only when the flow is chosen.
    """
    run(_reply_off(ready))


_ACCESS_TENANT = "00000000-0000-7000-8000-0000000000a4"
_ACCESS_WORKSPACE = "00000000-0000-7000-8000-0000000000a5"


async def _access_world(ready: SimpleNamespace):
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_ACCESS_TENANT}', 'access', 'Access', 'وصول', 'individual') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_ACCESS_WORKSPACE}', '{_ACCESS_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    applied = await ready.migrator.fetch_text(
        "select count(*) from profile_modules "
        f"where tenant_id = '{_ACCESS_TENANT}' and module_id = 'networks.x'"
    )
    if applied in (None, "", "0"):
        profiles = load_registered(ready.started.modules)
        sqls: list[str] = []
        apply_profile(
            profiles["profiles.personal"], profiles, ready.started.modules,
            ready.started.registries, _ACCESS_TENANT, sqls.append,
        )
        await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_ACCESS_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="access", workspace_id=UUID(_ACCESS_WORKSPACE),
    )
    store = PostgresConversationStore(
        {"database": ready.app}, registries=ready.started.registries,
    )
    return ctx, store


async def _removed_network(ready: SimpleNamespace) -> None:
    ctx, store = await _access_world(ready)
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-access", handle="access",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    flows = _Flows()
    host = Host(_Registry(_Poll(())), store, flows)

    async def once(external_id: str) -> None:
        host._registry._adapter.items = (ReceivedInteraction(
            network=NetworkId("x.network"), external_account_id="acct-access",
            kind="conversations.mention", external_id=external_id, external_user_id="person-access",
            occurred_at=now, visibility=Visibility.PUBLIC, text="hello", handle="ada",
        ),)
        await host.poll(ctx, account)
        await _work(ctx, host, flows)

    await once("post-open")
    assert flows.ran
    await ready.migrator.execute(
        "update profile_modules set enabled = false, kept_floors = true "
        f"where tenant_id = '{_ACCESS_TENANT}' and module_id = 'networks.x'"
    )
    ran = len(flows.ran)
    await once("post-removed")
    assert len(flows.ran) == ran
    stored = await ready.migrator.fetch_text(
        "select count(*) from conv_interactions "
        f"where tenant_id = '{_ACCESS_TENANT}' and external_id = 'post-removed'"
    )
    assert stored in (None, "", "0")


async def _disconnected_account(ready: SimpleNamespace) -> None:
    ctx, store = await _access_world(ready)
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-off", handle="off",
        status=AccountStatus.DISCONNECTED, connected_at=now,
    ))
    flows = _Flows()
    host = Host(_Registry(_Poll((ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id="acct-off",
        kind="conversations.mention", external_id="post-off", external_user_id="person-off",
        occurred_at=now, visibility=Visibility.PUBLIC, text="hello", handle="off",
    ),))), store, flows)
    assert await host.poll(ctx, account) == 0
    assert flows.ran == []
    stored = await ready.migrator.fetch_text(
        "select count(*) from conv_interactions "
        f"where tenant_id = '{_ACCESS_TENANT}' and external_id = 'post-off'"
    )
    assert stored in (None, "", "0")


async def _disabled_connection(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.ports import ChannelConnection
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    ctx, _store = await _access_world(ready)
    user, member, hook, connection = new_id(), new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'access@madeup.test', 'access@madeup.test', 'access') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{_ACCESS_TENANT}', '{user}', 'active', 'access') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_ACCESS_TENANT}', 'access-hook', 'channel') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{connection}', '{_ACCESS_TENANT}', 'channel.telegram', 'desk', '{hook}', 'disabled')"
    )
    seen = {"verified": 0}

    class _Channel:
        config = {"secrets": ready.vault}

        async def verify_webhook(self, headers, body, secret):
            del headers, body, secret
            seen["verified"] += 1
            return False

        async def parse_webhook(self, headers, body):
            del headers, body
            return ()

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection, chat_id, card
            raise AssertionError("a disabled connection sent a card")

    ready.vault._values[f"secret://{hook}"] = "hook-secret"
    desk = ApprovalDesk(ready.app, _Channel(), None, None, registries=ready.started.registries)
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
        secret_refs={"webhook_secret": f"secret://{hook}"},
    )
    try:
        await desk.issue_code(ctx, member)
    except PolicyRefused:
        pass
    links = await ready.migrator.fetch_text(
        "select count(*) from channel_links "
        f"where tenant_id = '{_ACCESS_TENANT}' and connection_id = '{connection}'"
    )
    assert links in (None, "", "0")
    await desk.receive(ctx, {"X-Telegram-Bot-Api-Secret-Token": "hook-secret"}, b"{}")
    assert seen["verified"] == 0


async def _reply_off(ready: SimpleNamespace) -> None:
    world = await _delivery_world(ready, "replyoff", hold=False)
    previous = await ready.migrator.fetch_text(
        "select case when enabled then 'on' else 'off' end from profile_options "
        f"where tenant_id = '{_RACE_TENANT}' and option_id = 'conversations.approval.reply'"
    )
    await ready.migrator.execute(
        "insert into profile_options (id, tenant_id, option_id, enabled) values "
        f"('{new_id()}', '{_RACE_TENANT}', 'conversations.approval.reply', false) "
        "on conflict (tenant_id, option_id) do update set enabled = false"
    )
    try:
        await world.flows._send(
            world.ctx, world.interaction, world.draft, world.version, None,
            "flows.answer", "conversations.reply",
        )
    except Exception:
        pass
    assert world.sender.sent == []
    if previous in ("on", "off"):
        await ready.migrator.execute(
            "update profile_options set enabled = "
            f"{'true' if previous == 'on' else 'false'} "
            f"where tenant_id = '{_RACE_TENANT}' and option_id = 'conversations.approval.reply'"
        )
    else:
        await ready.migrator.execute(
            "delete from profile_options "
            f"where tenant_id = '{_RACE_TENANT}' and option_id = 'conversations.approval.reply'"
        )


async def _wait_for_overlap(sender, first, second) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 15
    while loop.time() < deadline:
        if sender.in_send.is_set() and (first.done() or second.done()):
            return
        if first.done() and second.done():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("the two deliveries did not overlap")


async def _delivery_world(ready: SimpleNamespace, label: str, *, hold: bool = True):
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_RACE_TENANT}', 'race', 'Race', 'سباق', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_RACE_WORKSPACE}', '{_RACE_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    applied = await ready.migrator.fetch_text(
        "select count(*) from profile_modules "
        f"where tenant_id = '{_RACE_TENANT}' and module_id = 'networks.x'"
    )
    if applied in (None, "", "0"):
        profiles = load_registered(ready.started.modules)
        sqls: list[str] = []
        apply_profile(
            profiles["profiles.personal"], profiles, ready.started.modules,
            ready.started.registries, _RACE_TENANT, sqls.append,
        )
        await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_RACE_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=label, workspace_id=UUID(_RACE_WORKSPACE),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_RACE_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-{label}-{uuid4().hex[:8]}", handle=label,
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"person-{label}", handle=label, first_seen=now, last_seen=now,
    ))
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=f"post-{label}", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    )
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (interaction,))
    draft_id = await _draft(store, ctx, account_id, interaction.id, "First wording.", now)
    draft = await store.get_draft(ctx, draft_id)
    version = (await store.versions(ctx, draft_id))[-1]
    floors = tuple(
        entry.id for entry in ready.started.registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    sender = _RacingSender(floors, ready.vault._values[_APP_REF], hold=hold)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, sender, _Rules(), ready.started.registries, ready.app,
    )
    flows = FlowService(
        PostgresFlowStore(config), store, ready.started.registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        sender, modules=ready.started.modules,
    )
    return SimpleNamespace(
        ctx=ctx, flows=flows, sender=sender, interaction=interaction, draft=draft,
        version=version, account_id=account_id, now=now,
    )


def test_an_approval_card_is_not_sent_twice_and_a_stop_sends_none(ready: SimpleNamespace) -> None:
    """A card the provider accepted is not sent again, and a stop sends none.

    The review's failure: the provider accepts the card, then the connection
    times out before the note. Nothing records that, so another attempt sends
    a second card. A tenant stop switch is never asked, so it sends one too.
    """
    run(_card_once(ready))


class _NoteTimeout:
    """The chat connection dies after the provider has accepted, before the note."""

    def __init__(self, inner) -> None:
        self._inner = inner

    async def transaction(self, ctx, work):
        async def wrapped(session):
            class Proxy:
                async def execute(self, sql, args=()):
                    if "channel_messages" in sql:
                        raise TimeoutError("connection timed out")
                    return await session.execute(sql, args)

                async def fetch_one(self, sql, args=()):
                    return await session.fetch_one(sql, args)

                async def fetch_value(self, sql, args=()):
                    return await session.fetch_value(sql, args)

                async def fetch_all(self, sql, args=()):
                    return await session.fetch_all(sql, args)

            return await work(Proxy())

        return await self._inner.transaction(ctx, wrapped)


async def _card_once(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChannelConnection, SentMessage
    from kazsocial.modules.channels.services.desk import ApprovalDesk
    from kazsocial.modules.governor.ports import KillScope

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_CARD_TENANT}', 'carddesk', 'Card', 'بطاقة', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_CARD_WORKSPACE}', '{_CARD_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, _CARD_TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_CARD_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="card", workspace_id=UUID(_CARD_WORKSPACE),
    )
    store = PostgresConversationStore(
        {"database": ready.app}, registries=ready.started.registries,
    )
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_CARD_WORKSPACE)),
        network=NetworkId("x.network"), external_id="acct-card", handle="card",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    user, member, connection, link, hook = new_id(), new_id(), new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'card-member@madeup.test', 'card-member@madeup.test', 'Card')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{_CARD_TENANT}', '{user}', 'active', 'Card')"
    )
    card_role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{card_role}', '{_CARD_TENANT}', 'card-reviewer', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_CARD_TENANT}', '{card_role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_CARD_TENANT}', '{member}', '{card_role}', 'tenant')"
    )
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_CARD_TENANT}', 'card-hook', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{connection}', '{_CARD_TENANT}', 'channel.telegram', 'desk', '{hook}', 'active')"
    )
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link}', '{_CARD_TENANT}', '{member}', '{connection}', "
        "'staff-card', 'chat-card', now())"
    )
    text = "Please approve this reply."
    draft_id = DraftId(new_id())
    await store.create_draft(ctx, Draft(
        id=draft_id, account_id=account_id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=now,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text=text, language="en",
        written_at=now, by_agent=True,
    ))
    interaction = SimpleNamespace(
        account_id=account_id, id=InteractionId(new_id()), person_id=None,
    )
    draft = SimpleNamespace(id=draft_id)
    version = SimpleNamespace(number=1, text=text, needs_person=False)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, None, _Rules(), ready.started.registries, ready.app,
    )

    class _Channel:
        def __init__(self) -> None:
            self.sent: list[str] = []

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection
            self.sent.append(card.body)
            return SentMessage(external_id=f"msg-{len(self.sent)}", chat_id=chat_id)

    channel = _Channel()
    timed = _NoteTimeout(ready.app)
    desk = ApprovalDesk(
        timed, channel, governor._open_request, None,
        links=PostgresChannelLinks({"database": ready.app}),
        registries=ready.started.registries,
        effects=EffectService(
            PostgresEffectJournal({"database": timed}),
            PostgresKillSwitch({"database": timed}),
            None,  # type: ignore[arg-type]
        ),
    )
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
    )
    for _ in range(2):
        try:
            await desk.open_card(ctx, interaction, draft, version, None)
        except TimeoutError:
            pass
    assert channel.sent == [text]
    request_id = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select id::text from approval_requests where draft_id = %s",
        (draft_id,),
    ))
    requests = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from approval_requests where draft_id = %s",
        (draft_id,),
    ))
    assert int(requests) == 1
    journal = await ready.app.transaction(ctx, lambda session: session.fetch_one(
        "select status, detail, idempotency_key from effect_journal where kind = 'channel.card'",
    ))
    assert journal is not None
    # The card did arrive, so it is done; the journal says its record is owed
    # (round 6b, intake-3). test_round6b_desk.py proves the record is written later.
    assert journal["status"] == "done"
    assert "still to be written" in journal["detail"]
    assert str(request_id) in str(journal["idempotency_key"])
    assert str(link) in journal["idempotency_key"]
    noted = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from channel_messages where approval_request_id = %s",
        (request_id,),
    ))
    assert int(noted) == 0
    cards = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from channel_approval_cards where link_id = %s",
        (link,),
    ))
    assert int(cards) == 1

    stopped = DraftId(new_id())
    await store.create_draft(ctx, Draft(
        id=stopped, account_id=account_id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=now,
    ), DraftVersion(
        id=new_id(), draft_id=stopped, number=1, text="Do not send.", language="en",
        written_at=now, by_agent=True,
    ))
    await PostgresKillSwitch({"database": ready.app}).engage(
        ctx, KillScope.TENANT, "stop",
    )
    with pytest.raises(KillSwitchEngaged):
        await desk.open_card(
            ctx, interaction, SimpleNamespace(id=stopped),
            SimpleNamespace(number=1, text="Do not send.", needs_person=False), None,
        )
    assert channel.sent == [text]
    stopped_requests = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from approval_requests where draft_id = %s",
        (stopped,),
    ))
    assert int(stopped_requests) == 0


_REQUEST_LOCK = 14001408


def test_two_open_requests_for_one_draft_create_one(ready: SimpleNamespace) -> None:
    """Two openers that both pass the lookup still leave one pending request.

    The failure: each call reads no pending row, then both insert. The two
    calls run on two connections. A before-insert trigger waits on an
    advisory lock the test already holds, so both have finished the lookup
    before either insert continues.
    """
    run(_one_open_request(ready))


async def _one_open_request(ready: SimpleNamespace) -> None:
    import psycopg

    world = await _delivery_world(ready, "openreq", hold=False)
    governor = world.flows._governor
    proposed = ProposedAction(
        action="conversations.reply", account_id=world.account_id,
        interaction_id=world.interaction.id, person_id=world.interaction.person_id,
        text=world.version.text,
    )
    admin = ready.vault._values[_REF]
    conn = await psycopg.AsyncConnection.connect(admin, autocommit=True)
    await conn.execute(f"select pg_advisory_lock({_REQUEST_LOCK})")
    await ready.migrator.execute(
        "create or replace function kazsocial_test_hold_request() returns trigger "
        "language plpgsql security definer as $$ begin "
        f"perform pg_advisory_lock({_REQUEST_LOCK}); "
        f"perform pg_advisory_unlock({_REQUEST_LOCK}); return new; end $$"
    )
    await ready.migrator.execute(
        "drop trigger if exists kazsocial_test_hold_request on approval_requests"
    )
    await ready.migrator.execute(
        "create trigger kazsocial_test_hold_request before insert on approval_requests "
        "for each row execute function kazsocial_test_hold_request()"
    )
    barrier = asyncio.Barrier(2)

    async def open_one():
        await barrier.wait()
        return await governor._open_request(
            world.ctx, proposed, world.draft.id, world.version.number,
        )

    first = asyncio.create_task(open_one())
    second = asyncio.create_task(open_one())
    try:
        await _wait_for_lock_waiters(conn, _REQUEST_LOCK, 2)
        await conn.execute(f"select pg_advisory_unlock({_REQUEST_LOCK})")
        results = await asyncio.gather(first, second, return_exceptions=True)
    finally:
        await conn.execute(f"select pg_advisory_unlock({_REQUEST_LOCK})")
        if not first.done() or not second.done():
            await asyncio.gather(first, second, return_exceptions=True)
        await ready.migrator.execute(
            "drop trigger if exists kazsocial_test_hold_request on approval_requests"
        )
        await ready.migrator.execute("drop function if exists kazsocial_test_hold_request()")
        await conn.close()
    assert results[0] == results[1]
    assert not isinstance(results[0], Exception)
    count = await ready.app.transaction(world.ctx, lambda session: session.fetch_value(
        "select count(*) from approval_requests where draft_id = %s and status = 'pending' "
        "and executed_at is null",
        (world.draft.id,),
    ))
    assert int(count) == 1


async def _wait_for_lock_waiters(conn, key: int, needed: int) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 15
    while loop.time() < deadline:
        row = await (await conn.execute(
            "select count(*) from pg_locks where locktype = 'advisory' "
            f"and classid = 0 and objid = {int(key)} and not granted"
        )).fetchone()
        if row[0] >= needed:
            return
        await asyncio.sleep(0.02)
    raise AssertionError("the two requests did not overlap")


_CODE_TENANT = "00000000-0000-7000-8000-0000000000e7"


def test_one_code_is_redeemed_once(ready: SimpleNamespace) -> None:
    """Two redemptions of one code. Exactly one links, and it keeps that sender.

    The review's failure: both read the outstanding code, then both update
    the row by id. The second replaces the first sender and the direct chat.
    The two calls use two connections. Both reach the update before either
    runs it.
    """
    run(_one_redemption(ready))


class _HoldLinkUpdates:
    """Lets both redemptions reach the identity update before either runs it."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self._barrier = asyncio.Barrier(2)

    async def transaction(self, ctx, work, **kwargs):
        barrier = self._barrier

        async def wrapped(session):
            class Proxy:
                async def _hold(self, sql: str) -> None:
                    if sql.lstrip().lower().startswith(
                        "update channel_links set external_user_id"
                    ):
                        await asyncio.wait_for(barrier.wait(), 15)

                async def execute(self, sql, args=()):
                    await self._hold(sql)
                    return await session.execute(sql, args)

                async def fetch_one(self, sql, args=()):
                    await self._hold(sql)
                    return await session.fetch_one(sql, args)

                async def fetch_all(self, sql, args=()):
                    return await session.fetch_all(sql, args)

                async def fetch_value(self, sql, args=()):
                    return await session.fetch_value(sql, args)

            return await work(Proxy())

        return await self._inner.transaction(ctx, wrapped, **kwargs)


async def _one_redemption(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChatType

    user, member, connection = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_CODE_TENANT}', 'onetimecode', 'Code', 'رمز', 'company') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'code-member@madeup.test', 'code-member@madeup.test', 'Code')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{_CODE_TENANT}', '{user}', 'active', 'Code')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, status) values "
        f"('{connection}', '{_CODE_TENANT}', 'staff.desk', 'codes', 'disabled')"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(_CODE_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="redeem-race",
    )
    issued = await PostgresChannelLinks({"database": ready.app}).issue_code(
        ctx, member, "staff.desk", connection,
    )
    store = PostgresChannelLinks({"database": _HoldLinkUpdates(ready.app)})
    barrier = asyncio.Barrier(2)

    async def redeem(sender: str, chat: str):
        await barrier.wait()
        return await store.redeem_code(
            ctx, connection, issued.code, sender, ChatType.DIRECT, chat,
        )

    first = asyncio.create_task(redeem("sender-a", "chat-a"))
    second = asyncio.create_task(redeem("sender-b", "chat-b"))
    results = await asyncio.gather(first, second, return_exceptions=True)
    winners = [item for item in results if item is not None and not isinstance(item, Exception)]
    assert winners and not any(isinstance(item, Exception) for item in results)
    assert len(winners) == 1
    winner = "sender-a" if winners[0].chat_user_id == "sender-a" else "sender-b"
    winner_chat = "chat-a" if winner == "sender-a" else "chat-b"
    loser = "sender-b" if winner == "sender-a" else "sender-a"
    loser_chat = "chat-b" if winner == "sender-a" else "chat-a"
    stored = await ready.app.transaction(ctx, lambda session: session.fetch_one(
        "select external_user_id, external_chat_id from channel_links "
        "where verified_at is not null and revoked_at is null",
    ))
    assert stored is not None
    assert stored["external_user_id"] == winner
    assert stored["external_chat_id"] == winner_chat
    assert stored["external_user_id"] != loser
    assert stored["external_chat_id"] != loser_chat
    assert int(await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from channel_links where verified_at is not null and revoked_at is null",
    ))) == 1


def test_an_account_policy_is_not_applied_to_another_account(ready: SimpleNamespace) -> None:
    """Account A keeps its own policy when account B's policy has higher priority.

    The review's failure: the opener selects the highest-priority active policy
    by action alone. A reply on A receives B's one-reviewer policy. A policy
    the flow names, and that does not cover this account, is not substituted.
    Two policies of equal specificity and priority are a conflict, not a pick.
    """
    run(_account_policy(ready))


async def _account_policy(ready: SimpleNamespace) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_POLICY_TENANT}', 'policy-scope', 'Policy', 'سياسة', 'company') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_POLICY_WORKSPACE}', '{_POLICY_TENANT}', 'home', 'Home', 'البيت'), "
        f"('{_POLICY_OTHER_WORKSPACE}', '{_POLICY_TENANT}', 'other', 'Other', 'آخر') "
        "on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules, ready.started.registries,
        _POLICY_TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_POLICY_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="policy-scope", workspace_id=UUID(_POLICY_WORKSPACE),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_a = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_POLICY_WORKSPACE)),
        network=NetworkId("x.network"), external_id="acct-policy-a", handle="policy-a",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account_b = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_POLICY_WORKSPACE)),
        network=NetworkId("x.network"), external_id="acct-policy-b", handle="policy-b",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_a = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_a, network=NetworkId("x.network"),
        external_user_id="person-policy-a", handle="amina", first_seen=now, last_seen=now,
    ))
    interaction_a = InteractionId(new_id())
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_a, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_a, account_id=account_a, network=NetworkId("x.network"),
        kind="conversations.mention", external_id="post-policy-a", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_a, text="hello", language="en",
    ),))
    draft_a = await _draft(store, ctx, account_a, interaction_a, "Reply for account A.", now)
    draft_named = await _draft(store, ctx, account_a, interaction_a, "Named policy must not apply.", now)
    draft_conflict = await _draft(store, ctx, account_a, interaction_a, "Equal policies conflict.", now)
    policy_a, policy_b, policy_far, policy_global = new_id(), new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, workspace_id, account_id, action, required_approvals, priority) values "
        f"('{policy_a}', '{_POLICY_TENANT}', null, '{account_a}', 'conversations.reply', 2, 1), "
        f"('{policy_b}', '{_POLICY_TENANT}', null, '{account_b}', 'conversations.reply', 1, 100), "
        f"('{policy_far}', '{_POLICY_TENANT}', '{_POLICY_OTHER_WORKSPACE}', null, "
        f"'conversations.reply', 1, 200), "
        f"('{policy_global}', '{_POLICY_TENANT}', null, null, 'conversations.reply', 1, 50)"
    )
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, _Sender((), _claimed_unused), _Rules(),
        ready.started.registries, ready.app,
    )
    proposed = ProposedAction(
        action="conversations.reply", account_id=account_a, interaction_id=interaction_a,
        person_id=person_a, text="Reply for account A.",
    )
    request = await governor._open_request(ctx, proposed, draft_a, 1)
    stored = await ready.migrator.fetch_text(
        "select policy_id::text || ':' || required_approvals::text "
        f"from approval_requests where id = '{request}'"
    )
    assert stored == f"{policy_a}:2"
    with pytest.raises(PolicyRefused):
        await governor._open_request(
            ctx, ProposedAction(
                action="conversations.reply", account_id=account_a, interaction_id=interaction_a,
                person_id=person_a, text="Named policy must not apply.",
            ), draft_named, 1, policy_b,
        )
    assert await ready.migrator.fetch_text(
        f"select count(*)::text from approval_requests where draft_id = '{draft_named}'"
    ) == "0"
    policy_tie = new_id()
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, account_id, action, required_approvals, priority) values "
        f"('{policy_tie}', '{_POLICY_TENANT}', '{account_a}', 'conversations.reply', 9, 1)"
    )
    with pytest.raises(PolicyRefused):
        await governor._open_request(
            ctx, ProposedAction(
                action="conversations.reply", account_id=account_a, interaction_id=interaction_a,
                person_id=person_a, text="Equal policies conflict.",
            ), draft_conflict, 1,
        )
    assert await ready.migrator.fetch_text(
        f"select count(*)::text from approval_requests where draft_id = '{draft_conflict}'"
    ) == "0"
    named = ApprovalPolicyId(UUID(str(policy_global)))
    desk = _PolicyDesk()
    flows = FlowService(PostgresFlowStore(config), store, approvals=desk)
    flow = Flow(
        id=FlowId(new_id()), name="scoped", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.POLICY, approval_policy_id=named,
    )
    await flows._store.create_flow(ctx, flow)
    record = SendRecord(
        account=SimpleNamespace(network="x.network"),
        interaction=SimpleNamespace(
            id=interaction_a, account_id=account_a, person_id=person_a,
            external_id="post-policy-a", conversation_id=None,
        ),
        conversation=None, person=None,
        draft=SimpleNamespace(id=draft_a, action="conversations.reply"),
        version=SimpleNamespace(number=1, text="Named policy must not apply.", needs_person=False),
        digest="digest", flow=flow, flow_action="flows.answer",
        semantics=SimpleNamespace(private=False, use=None, action="conversations.reply"),
        audience=person_a, approval_required=True, approval_policy_id=named,
    )
    asked = await governor.decide(
        ctx, ProposedAction(
            action="conversations.reply", account_id=account_a, interaction_id=interaction_a,
            person_id=person_a, text="Named policy must not apply.",
            draft_id=draft_a, draft_version=1,
        ), requires_approval=True,
    )
    with pytest.raises(PolicyRefused):
        await flows._wait(ctx, record, asked)
    assert desk.policy_id == named


class _PolicyDesk:
    """Records the policy the flow asked the desk to open, then stops."""

    def __init__(self) -> None:
        self.policy_id = None

    async def open_request(self, ctx, interaction, draft, version, proposed=None, policy_id=None):
        del ctx, interaction, draft, version, proposed
        self.policy_id = policy_id
        raise PolicyRefused("stop after the policy is seen", policy_id="approval")


async def _claimed_unused() -> bool:
    return False


def test_the_desk_does_not_disclose_a_draft_to_unrelated_staff(ready: SimpleNamespace) -> None:
    """A linked employee who cannot approve this account does not receive the draft.

    The review's failure: every active link with a direct chat is sent the
    text. The approval guard rejects that employee only after the text is gone.
    """
    run(_desk_recipients(ready))


def test_a_press_on_another_link_does_not_decide_the_card(ready: SimpleNamespace) -> None:
    """A card is decided only by the link that was issued, and its channel stays.

    The review's failure: the same member, linked on a second connection,
    submits the card reference there. The original link is still valid, so
    the decision is stored and the channel is overwritten.
    """
    run(_other_link(ready))


async def _desk_recipients(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChannelConnection, SentMessage
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_DESK_TENANT}', 'desk-scope', 'Desk', 'مكتب', 'company') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_DESK_WORKSPACE}', '{_DESK_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, _DESK_TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_DESK_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="desk-scope", workspace_id=UUID(_DESK_WORKSPACE),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_DESK_WORKSPACE)),
        network=NetworkId("x.network"), external_id="acct-desk", handle="desk",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    reviewer, support = await _member(ready, _DESK_TENANT, "reviewer-desk"), await _member(
        ready, _DESK_TENANT, "support-desk",
    )
    role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_DESK_TENANT}', 'reviewer-desk', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_DESK_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_DESK_TENANT}', '{reviewer}', '{role}', 'tenant')"
    )
    connection, reviewer_link, support_link, hook = new_id(), new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_DESK_TENANT}', 'desk-hook', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{connection}', '{_DESK_TENANT}', 'channel.telegram', 'desk', '{hook}', 'active')"
    )
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{reviewer_link}', '{_DESK_TENANT}', '{reviewer}', '{connection}', "
        "'reviewer-user', 'chat-reviewer', now()), "
        f"('{support_link}', '{_DESK_TENANT}', '{support}', '{connection}', "
        "'support-user', 'chat-support', now())"
    )
    text = "Confidential draft for the reviewer only."
    draft_id = await _draft_only(store, ctx, account_id, text, now)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, None, _Rules(), ready.started.registries, ready.app,
    )

    class _Channel:
        def __init__(self) -> None:
            self.sent: list[str] = []

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection
            self.sent.append(f"{chat_id}:{card.body}")
            return SentMessage(external_id=f"msg-{len(self.sent)}", chat_id=chat_id)

    channel = _Channel()
    desk = ApprovalDesk(
        ready.app, channel, governor._open_request, None,
        links=PostgresChannelLinks({"database": ready.app}),
        registries=ready.started.registries,
        effects=EffectService(
            PostgresEffectJournal(config), PostgresKillSwitch(config), None,  # type: ignore[arg-type]
        ),
    )
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
    )
    interaction = SimpleNamespace(account_id=account_id, id=InteractionId(new_id()), person_id=None)
    await desk.open_card(
        ctx, interaction, SimpleNamespace(id=draft_id),
        SimpleNamespace(number=1, text=text, needs_person=False), None,
    )
    assert channel.sent == [f"chat-reviewer:{text}"]
    leaked = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from channel_messages where member_id = %s",
        (support,),
    ))
    assert int(leaked) == 0
    support_cards = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from channel_approval_cards where member_id = %s",
        (support,),
    ))
    assert int(support_cards) == 0
    reviewer_cards = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from channel_approval_cards where link_id = %s",
        (reviewer_link,),
    ))
    assert int(reviewer_cards) == 1


async def _other_link(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.ports import ChannelConnection
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_LINK_TENANT}', 'link-bind', 'Link', 'ربط', 'company') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_LINK_WORKSPACE}', '{_LINK_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(_LINK_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="link-bind", workspace_id=UUID(_LINK_WORKSPACE),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_LINK_WORKSPACE)),
        network=NetworkId("x.network"), external_id="acct-link", handle="link",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    member = await _member(ready, _LINK_TENANT, "two-links")
    role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_LINK_TENANT}', 'reviewer-link', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_LINK_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_LINK_TENANT}', '{member}', '{role}', 'tenant')"
    )
    first, second, hook_a, hook_b = new_id(), new_id(), new_id(), new_id()
    link_a, link_b = new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook_a}', '{_LINK_TENANT}', 'alpha-hook', 'channel'), "
        f"('{hook_b}', '{_LINK_TENANT}', 'beta-hook', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{first}', '{_LINK_TENANT}', 'channel.alpha', 'alpha', '{hook_a}', 'active'), "
        f"('{second}', '{_LINK_TENANT}', 'channel.beta', 'beta', '{hook_b}', 'active')"
    )
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link_a}', '{_LINK_TENANT}', '{member}', '{first}', 'user-a', 'chat-a', now()), "
        f"('{link_b}', '{_LINK_TENANT}', '{member}', '{second}', 'user-b', 'chat-b', now())"
    )
    draft_id = await _draft_only(store, ctx, account_id, "Decide on the original link.", now)
    request, card = new_id(), new_id()
    await ready.migrator.execute(
        "insert into approval_requests (id, tenant_id, workspace_id, subject_type, subject_id, "
        "draft_id, draft_version, requested_by_kind, required_approvals, expires_at, summary, "
        "action, subject_digest, account_id) values ("
        f"'{request}', '{_LINK_TENANT}', '{_LINK_WORKSPACE}', 'thread', '{new_id()}', "
        f"'{draft_id}', 1, 'agent', 1, now() + interval '1 day', 'waiting', "
        f"'conversations.reply', 'digest', '{account_id}')"
    )
    await ready.migrator.execute(
        "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
        "member_id, draft_id, draft_version, channel, expires_at) values ("
        f"'{card}', '{_LINK_TENANT}', '{request}', '{link_a}', '{member}', "
        f"'{draft_id}', 1, 'channel.alpha', now() + interval '1 day')"
    )
    desk = ApprovalDesk(ready.app, None, None, None)
    desk.connection = ChannelConnection(
        id=second, kind="channel.beta", name="beta", adapter="channel.beta",
    )
    await desk._press(
        ctx, desk.connection,
        SimpleNamespace(button_payload=f"approve:{card}", sender_id="user-b"),
    )
    stored = await ready.migrator.fetch_text(
        "select status || ':' || channel from channel_approval_cards "
        f"where id = '{card}'"
    )
    assert stored == "pending:channel.alpha"
    decisions = await ready.migrator.fetch_text(
        f"select count(*)::text from approval_decisions where request_id = '{request}'"
    )
    assert decisions == "0"


async def _member(ready, tenant: str, name: str):
    user, member = new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{name}-{tenant}@madeup.test', "
        f"'{name}-{tenant}@madeup.test', '{name}')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', '{name}')"
    )
    return member


def test_a_refused_or_unknown_approval_is_not_recorded_as_done(ready: SimpleNamespace) -> None:
    """A refused or unknown send after approval is not a completed run.

    The review's failure: ``_publish_approved`` calls ``finish_waiting`` and
    ``mark_sent`` after ``_deliver`` whatever the network returned. A refused
    send and an unknown send both become a done run, and the approval is
    marked sent. An unknown send has no established execution.
    """
    run(_approval_outcomes(ready))


class _OutcomeSender:
    """A network that allows every floor and returns one fixed outcome."""

    def __init__(self, floors: tuple[str, ...], outcome: Outcome) -> None:
        self._floors = floors
        self._outcome = outcome
        self.sent: list[str] = []

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.sent.append(content.text)
        return EffectResult(self._outcome, content.extras["effect_id"], external_id="out-1")


class _SentRecord:
    """The desk's ``mark_sent``. It records the call, then stores the execution."""

    def __init__(self, executed) -> None:
        self.calls: list = []
        self._executed = executed

    async def mark_sent(self, ctx, request_id) -> None:
        self.calls.append(request_id)
        await self._executed(ctx, request_id)


async def _approval_outcomes(ready: SimpleNamespace) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_OUTCOME_TENANT}', 'outcome', 'Outcome', 'نتيجة', 'company') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_OUTCOME_WORKSPACE}', '{_OUTCOME_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules, ready.started.registries,
        _OUTCOME_TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver) "
        f"values ('{new_id()}', '{_OUTCOME_TENANT}', 'conversations.reply', 1, 0, false)"
    )
    refused = await _one_approved_send(ready, "refused", Outcome.REFUSED)
    unknown = await _one_approved_send(ready, "unknown", Outcome.UNKNOWN)
    done = await _one_approved_send(ready, "done", Outcome.DONE)
    assert refused["status"] == "refused"
    assert refused["run_kept"] == "1"
    assert refused["slot"] == "0"
    assert refused["marked"] == []
    assert unknown["status"] == "unknown"
    assert unknown["slot"] == "1"
    assert unknown["marked"] == []
    assert done["status"] == "done"
    assert done["slot"] == "1"
    assert done["marked"] == [done["request"]]
    # executed_at means the action ran; the claim has its own column.
    for label, stored in (("refused", refused), ("unknown", unknown), ("done", done)):
        assert stored["claimed"] == "t", f"{label}: the claim was not recorded"
    assert refused["executed"] == "f", "a refused send was recorded as executed"
    assert unknown["executed"] == "f", "an unknown send was recorded as executed"
    assert done["executed"] == "t", "a done send was not recorded as executed"


async def _one_approved_send(ready: SimpleNamespace, label: str, outcome: Outcome) -> dict:
    ctx = Context(
        tenant_id=TenantId(UUID(_OUTCOME_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=f"outcome-{label}", workspace_id=UUID(_OUTCOME_WORKSPACE),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_OUTCOME_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-{label}", handle=label,
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"person-{label}", handle=label, first_seen=now, last_seen=now,
    ))
    interaction_id = InteractionId(new_id())
    external = f"post-{label}"
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_id, account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=external, visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    ),))
    text = f"Approved wording {label}."
    draft_id = await _draft(store, ctx, account_id, interaction_id, text, now)
    member = await _member(ready, _OUTCOME_TENANT, f"reviewer-{label}")
    role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_OUTCOME_TENANT}', 'reviewer-{label}', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_OUTCOME_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_OUTCOME_TENANT}', '{member}', '{role}', 'tenant')"
    )
    floors = tuple(
        entry.id for entry in ready.started.registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    sender = _OutcomeSender(floors, outcome)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, sender, _Rules(), ready.started.registries, ready.app,
    )
    request = await governor._open_request(ctx, ProposedAction(
        action="conversations.reply", account_id=account_id, interaction_id=interaction_id,
        person_id=person_id, text=text,
    ), draft_id, 1)
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_OUTCOME_TENANT}', '{request}', '{member}', 'approve', 'desk')"
    )
    flows = PostgresFlowStore(config)
    post_key = hashlib.sha256(f"{account_id}:{external}".encode()).hexdigest()
    answer_id = new_id()
    run_id = FlowRunId(new_id())
    await flows.start_reply(ctx, FlowRun(
        id=run_id, flow_id=None, action_id="flows.answer",
        status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
        interaction_id=interaction_id, account_id=account_id, person_id=person_id,
        draft_id=draft_id, answer_id=answer_id,
    ), FlowAnswer(id=answer_id, account_id=account_id, post_key=post_key))
    await flows.set_waiting_request(ctx, run_id, request, None)
    recorded = _SentRecord(governor._mark_executed)
    service = FlowService(
        flows, store, ready.started.registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        sender, approvals=recorded, modules=ready.started.modules,
    )
    result = await service._publish_approved(ctx, interaction_id)
    assert result.outcome is outcome
    assert sender.sent == [text]
    status = await ready.migrator.fetch_text(
        f"select status from flow_runs where id = '{run_id}'"
    )
    kept = await ready.migrator.fetch_text(
        f"select count(*)::text from flow_runs where id = '{run_id}'"
    )
    slot = await ready.migrator.fetch_text(
        "select count(*)::text from flow_answers "
        f"where account_id = '{account_id}' and post_key = '{post_key}'"
    )
    claimed = await ready.migrator.fetch_text(
        f"select claimed_at is not null from approval_requests where id = '{request}'"
    )
    executed = await ready.migrator.fetch_text(
        f"select executed_at is not null from approval_requests where id = '{request}'"
    )
    return {
        "status": status, "run_kept": kept, "slot": slot,
        "marked": list(recorded.calls), "request": request,
        "claimed": claimed, "executed": executed,
    }


def test_an_approval_resumes_the_waiting_flow(ready: SimpleNamespace) -> None:
    """Staff approve a card and the waiting reply goes out. Nobody calls the private sender.

    The review's failure: the button updates the database and the waiting run
    stays there. Rejection and expiry close that run without a send.
    A superseded request does not send, and the replacement approval does.
    A second press does not send again.
    """
    run(_approval_resumes(ready))


def test_two_approval_resumes_send_once(ready: SimpleNamespace) -> None:
    """Two workers resume one approval. Exactly one reply leaves.

    The two polls run on two connections. The first send holds an advisory
    lock until the other poll has finished, so the overlap is forced.
    """
    run(_approval_resume_race(ready))


class _ResumeSender:
    """Allows every floor of the network under test and records each reply."""

    def __init__(self, floors: tuple[str, ...], dsn: str = "", *, hold: bool = False) -> None:
        self._floors = floors
        self._dsn = dsn
        self._hold = hold
        self.mode = "allow"
        self.sent: list[str] = []
        self.in_send = asyncio.Event()
        self.release = asyncio.Event()
        self._conn = None

    async def check(self, ctx, proposed):
        del ctx, proposed
        if self.mode == "bad":
            return tuple(FloorVerdict(floor_id, "false") for floor_id in self._floors)
        return tuple(
            FloorVerdict(floor_id, self.mode != "refuse") for floor_id in self._floors
        )

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        return FetchResult(interactions=(), cursor="0")

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.sent.append(content.text)
        if self._hold and len(self.sent) == 1 and self._conn is None:
            import psycopg

            self._conn = await psycopg.AsyncConnection.connect(self._dsn, autocommit=True)
            await self._conn.execute(f"select pg_advisory_lock({_RESUME_LOCK})")
            self.in_send.set()
            await self.release.wait()
            await self._conn.execute(f"select pg_advisory_unlock({_RESUME_LOCK})")
            await self._conn.close()
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="resumed")


async def _approval_resumes(ready: SimpleNamespace) -> None:
    world = await _resume_org(ready, hold=False)
    approved = await _waiting_reply(ready, world, "approved", "Approved wording.")
    world.channel.press(f"approve:{approved['card']}")
    await world.desk.receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert await _card_state(ready, approved["card"]) == "accepted"
    assert world.sender.sent == ["Approved wording."]
    assert await _run_state(ready, approved["run"]) == "done"
    assert await _completion(ready, approved["request"], "approved") == "dispatched"
    await world.desk.receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["Approved wording."]

    rejected = await _waiting_reply(ready, world, "rejected", "Rejected wording.")
    world.channel.press(f"reject:{rejected['card']}")
    await world.desk.receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert await _card_state(ready, rejected["card"]) == "rejected"
    assert "Rejected wording." not in world.sender.sent
    assert await _run_state(ready, rejected["run"]) == "refused"
    assert await _slot_count(ready, rejected) == "0"
    assert await _completion(ready, rejected["request"], "rejected") == "dispatched"

    expired = await _waiting_reply(ready, world, "expired", "Expired wording.")
    await ready.migrator.execute(
        "update approval_requests set expires_at = now() - interval '1 minute' "
        f"where id = '{expired['request']}'"
    )
    assert await world.host.poll(world.ctx, expired["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert "Expired wording." not in world.sender.sent
    assert await _run_state(ready, expired["run"]) == "refused"
    assert await _request_state(ready, expired["request"]) == "expired"
    assert await _completion(ready, expired["request"], "expired") == "dispatched"

    stale_card = await _waiting_reply(ready, world, "stale-card", "Card expired wording.")
    await ready.migrator.execute(
        "update channel_approval_cards set expires_at = now() - interval '1 minute' "
        f"where id = '{stale_card['card']}'"
    )
    world.channel.press(f"approve:{stale_card['card']}")
    # What a late presser is told is tested in test_round6b_desk.py.
    await world.desk.receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert await _card_state(ready, stale_card["card"]) == "expired"
    assert "Card expired wording." not in world.sender.sent
    assert await _run_state(ready, stale_card["run"]) == "refused"
    assert await _request_state(ready, stale_card["request"]) == "expired"

    replaced = await _waiting_reply(ready, world, "replaced", "Old wording.")
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=replaced["draft"], number=2, text="New wording.",
        language="en", written_at=datetime.now(timezone.utc), by_agent=True,
    ))
    assert await world.host.poll(world.ctx, replaced["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert "Old wording." not in world.sender.sent
    assert "New wording." not in world.sender.sent
    assert await _run_state(ready, replaced["run"]) == "waiting_for_approval"
    assert await _completion(ready, replaced["request"], "superseded") == "dispatched"
    fresh = await world.governor._open_request(world.ctx, ProposedAction(
        action="conversations.reply", account_id=replaced["account"],
        interaction_id=replaced["interaction"], person_id=replaced["person"],
        text="New wording.",
    ), replaced["draft"], 2)
    card = await _card_for(ready, world, fresh, replaced["draft"], 2)
    world.channel.press(f"approve:{card}")
    await world.desk.receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["Approved wording.", "New wording."]
    assert await _run_state(ready, replaced["run"]) == "done"


async def _approval_resume_race(ready: SimpleNamespace) -> None:
    world = await _resume_org(ready, hold=True)
    case = await _waiting_reply(ready, world, "race", "One race wording.")
    member = world.member
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{case['request']}', '{member}', "
        "'approve', 'desk')"
    )
    barrier = asyncio.Barrier(2)

    async def poll():
        await barrier.wait()
        await world.host.poll(world.ctx, case["account"])
        return await _work(world.ctx, world.host, world.flows)

    first = asyncio.create_task(poll())
    second = asyncio.create_task(poll())
    sender = world.sender
    try:
        await _wait_for_overlap(sender, first, second)
        if sender.in_send.is_set():
            import psycopg

            conn = await psycopg.AsyncConnection.connect(sender._dsn, autocommit=True)
            try:
                got = (await (await conn.execute(
                    f"select pg_try_advisory_lock({_RESUME_LOCK})"
                )).fetchone())[0]
                assert got is False
            finally:
                await conn.close()
    finally:
        sender.release.set()
        await asyncio.gather(first, second)
    assert sender.sent == ["One race wording."]


async def _resume_org(ready: SimpleNamespace, *, hold: bool):
    """A fresh organisation, so one test's waiting runs never reach the next.

    The tenant and workspace ids are module-level because the helpers below name
    them in SQL. Each call replaces them, and every helper that runs after it
    reads the current pair.
    """
    from kazsocial.modules.channels.ports import (
        ChannelConnection, ChatType, IncomingMessage, MessageKind,
    )
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    global _RESUME_TENANT, _RESUME_WORKSPACE
    _RESUME_TENANT = str(new_id())
    _RESUME_WORKSPACE = str(new_id())
    slug = "resume-" + _RESUME_TENANT.replace("-", "")[:12]
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_RESUME_TENANT}', '{slug}', 'Resume', 'استئناف', 'company') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_RESUME_WORKSPACE}', '{_RESUME_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    applied = await ready.migrator.fetch_text(
        "select count(*) from profile_modules "
        f"where tenant_id = '{_RESUME_TENANT}' and module_id = 'networks.x'"
    )
    if applied in (None, "", "0"):
        profiles = load_registered(ready.started.modules)
        sqls: list[str] = []
        apply_profile(
            profiles["profiles.company"], profiles, ready.started.modules,
            ready.started.registries, _RESUME_TENANT, sqls.append,
        )
        await ready.migrator.execute(sqls[0])
        await ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver) "
            f"values ('{new_id()}', '{_RESUME_TENANT}', 'conversations.reply', 1, 0, false)"
        )
    ctx = Context(
        tenant_id=TenantId(UUID(_RESUME_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="resume", workspace_id=UUID(_RESUME_WORKSPACE),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    floors = tuple(
        entry.id for entry in ready.started.registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    sender = _ResumeSender(floors, ready.vault._values[_APP_REF], hold=hold)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, sender, _Rules(), ready.started.registries, ready.app,
    )
    hook, connection, member = new_id(), new_id(), await _resume_member(ready)
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_RESUME_TENANT}', 'resume-hook-{hook}', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections "
        "(id, tenant_id, kind, name, signing_secret_ref_id, status) "
        f"values ('{connection}', '{_RESUME_TENANT}', 'channel.telegram', "
        f"'desk-{connection}', '{hook}', 'active')"
    )
    ready.vault._values[f"secret://{hook}"] = "hook-secret"

    class _Press:
        config = {"secrets": ready.vault}

        def __init__(self) -> None:
            self.payload = ""

        def press(self, payload: str) -> None:
            self.payload = payload

        async def verify_webhook(self, headers, body, secret):
            del headers, body
            return secret == "hook-secret"

        async def parse_webhook(self, headers, body):
            del headers, body
            return (IncomingMessage(
                kind=MessageKind.BUTTON_PRESS, chat_id="chat-resume", chat_type=ChatType.DIRECT,
                sender_id="staff-resume", external_id="press-resume",
                received_at=datetime.now(timezone.utc), button_payload=self.payload,
            ),)

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection, chat_id, card
            raise AssertionError("the resume test does not send a card")

    channel = _Press()
    desk = ApprovalDesk(
        ready.app, channel, governor._open_request, governor._mark_executed,
        registries=ready.started.registries,
        effects=EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
    )
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
        secret_refs={"webhook_secret": f"secret://{hook}"},
    )
    service = FlowService(
        PostgresFlowStore(config), store, ready.started.registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        sender, approvals=desk, modules=ready.started.modules,
    )
    host = Host(_Registry(sender), store, service)
    return SimpleNamespace(
        ctx=ctx, store=store, governor=governor, sender=sender, desk=desk, host=host,
        channel=channel, member=member, connection=connection, flows=service,
    )


async def _resume_member(ready: SimpleNamespace):
    found = await ready.migrator.fetch_text(
        "select id::text from members "
        f"where tenant_id = '{_RESUME_TENANT}' and display_name = 'Resume'"
    )
    if found:
        return UUID(found)
    user, member, role = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'resume-{_RESUME_TENANT}@madeup.test', "
        f"'resume-{_RESUME_TENANT}@madeup.test', 'Resume')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{_RESUME_TENANT}', '{user}', 'active', 'Resume')"
    )
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_RESUME_TENANT}', 'resume-reviewer', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{member}', '{role}', 'tenant')"
    )
    return member


async def _waiting_reply(ready: SimpleNamespace, world, label: str, text: str) -> dict:
    now = datetime.now(timezone.utc)
    account_id = await world.store.save_account(world.ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_RESUME_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-{label}-{_RESUME_TENANT[-12:]}", handle=label,
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await world.store.upsert_person(world.ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"person-{label}", handle=label, first_seen=now, last_seen=now,
    ))
    interaction_id = InteractionId(new_id())
    external = f"post-{label}"
    await world.store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_id, account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=external, visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    ),))
    draft_id = await _draft(world.store, world.ctx, account_id, interaction_id, text, now)
    request = await world.governor._open_request(world.ctx, ProposedAction(
        action="conversations.reply", account_id=account_id, interaction_id=interaction_id,
        person_id=person_id, text=text,
    ), draft_id, 1)
    link = await _resume_link(ready, world)
    card = await _card_for(ready, world, request, draft_id, 1, link)
    post_key = hashlib.sha256(f"{account_id}:{external}".encode()).hexdigest()
    answer_id = new_id()
    run_id = FlowRunId(new_id())
    await PostgresFlowStore({"database": ready.app}).start_reply(world.ctx, FlowRun(
        id=run_id, flow_id=None, action_id="flows.answer",
        status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
        interaction_id=interaction_id, account_id=account_id, person_id=person_id,
        draft_id=draft_id, answer_id=answer_id,
    ), FlowAnswer(id=answer_id, account_id=account_id, post_key=post_key))
    await PostgresFlowStore({"database": ready.app}).set_waiting_request(
        world.ctx, run_id, request, None,
    )
    await PostgresFlowStore({"database": ready.app}).mark_cards_sent(world.ctx, run_id)
    return {
        "account": account_id, "person": person_id, "interaction": interaction_id,
        "draft": draft_id, "request": request, "card": card, "run": run_id,
        "post_key": post_key,
    }


async def _resume_link(ready: SimpleNamespace, world):
    found = await ready.migrator.fetch_text(
        "select id::text from channel_links "
        f"where tenant_id = '{_RESUME_TENANT}' and connection_id = '{world.connection}' "
        "and external_user_id = 'staff-resume'"
    )
    if found:
        return UUID(found)
    link = new_id()
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link}', '{_RESUME_TENANT}', '{world.member}', '{world.connection}', "
        "'staff-resume', 'chat-resume', now())"
    )
    return link


async def _card_for(ready, world, request, draft_id, number, link=None):
    card = new_id()
    link_id = link if link is not None else await _resume_link(ready, world)
    await ready.migrator.execute(
        "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
        "member_id, draft_id, draft_version, channel, expires_at) values ("
        f"'{card}', '{_RESUME_TENANT}', '{request}', '{link_id}', '{world.member}', "
        f"'{draft_id}', {number}, 'channel.telegram', now() + interval '1 day')"
    )
    return card


async def _card_state(ready, card) -> str:
    return str(await ready.migrator.fetch_text(
        f"select status from channel_approval_cards where id = '{card}'"
    ))


async def _run_state(ready, run_id) -> str:
    return str(await ready.migrator.fetch_text(
        f"select status from flow_runs where id = '{run_id}'"
    ))


async def _request_state(ready, request) -> str:
    return str(await ready.migrator.fetch_text(
        f"select status from approval_requests where id = '{request}'"
    ))


async def _slot_count(ready, case) -> str:
    return str(await ready.migrator.fetch_text(
        "select count(*)::text from flow_answers "
        f"where account_id = '{case['account']}' and post_key = '{case['post_key']}'"
    ))


async def _completion(ready, request, status: str) -> str:
    found = await ready.migrator.fetch_text(
        "select status from domain_events "
        f"where aggregate_id = '{request}' and payload->>'status' = '{status}'"
    )
    return "" if found is None else str(found)


def test_an_opt_out_between_claim_and_recovery_sends_nothing(ready: SimpleNamespace) -> None:
    """A claim with no journal must not send after the person opts out or is restricted.

    The approval is claimed, then the process stops before the network call.
    Recovery is the path that used to send. The opt-out and the restriction
    are stored before that recovery runs.
    """
    run(_opt_out_after_claim(ready))


def test_a_floor_that_now_refuses_sends_nothing(ready: SimpleNamespace) -> None:
    """A floor that refuses after the claim, including the string ``false``, sends nothing."""
    run(_floor_after_claim(ready))


def test_a_claimed_approval_with_no_journal_sends_once(ready: SimpleNamespace) -> None:
    """Recovery after a claim and no journal row sends once, through ``_permit_for_claimed``."""
    run(_claimed_sends_once(ready))


async def _opt_out_after_claim(ready: SimpleNamespace) -> None:
    world = await _resume_org(ready, hold=False)
    opted = await _claim_without_send(ready, world, "opted", "Do not send this.")
    await ready.migrator.execute(
        "update conv_people set tags = array['never_reply'] "
        f"where id = '{opted['person']}'"
    )
    assert await world.host.poll(world.ctx, opted["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == []
    assert await _effect_count(ready, opted["interaction"]) == "0"
    assert await _run_state(ready, opted["run"]) == "refused"

    restricted = await _claim_without_send(ready, world, "restricted", "Do not send restricted.")
    await ready.migrator.execute(
        f"update conv_people set restricted = true where id = '{restricted['person']}'"
    )
    assert await world.host.poll(world.ctx, restricted["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == []
    assert await _effect_count(ready, restricted["interaction"]) == "0"
    assert await _run_state(ready, restricted["run"]) == "refused"


async def _floor_after_claim(ready: SimpleNamespace) -> None:
    world = await _resume_org(ready, hold=False)
    denied = await _claim_without_send(ready, world, "floor-no", "A floor now refuses.")
    world.sender.mode = "refuse"
    assert await world.host.poll(world.ctx, denied["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == []
    assert await _effect_count(ready, denied["interaction"]) == "0"
    assert await _run_state(ready, denied["run"]) == "refused"

    shaped = await _resume_org(ready, hold=False)
    bad = await _claim_without_send(ready, shaped, "floor-bad", "A false string is not permission.")
    shaped.sender.mode = "bad"
    assert await shaped.host.poll(shaped.ctx, bad["account"]) == 0
    await _work(shaped.ctx, shaped.host, shaped.flows)
    assert shaped.sender.sent == []
    assert await _effect_count(ready, bad["interaction"]) == "0"
    assert await _run_state(ready, bad["run"]) == "refused"


async def _claimed_sends_once(ready: SimpleNamespace) -> None:
    world = await _resume_org(ready, hold=False)
    case = await _claim_without_send(ready, world, "claimed-once", "Send this once.")
    assert await world.host.poll(world.ctx, case["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["Send this once."]
    assert await _effect_count(ready, case["interaction"]) == "1"
    assert await _run_state(ready, case["run"]) == "done"
    assert await world.host.poll(world.ctx, case["account"]) == 0
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["Send this once."]
    assert await _effect_count(ready, case["interaction"]) == "1"


async def _claim_without_send(ready: SimpleNamespace, world, label: str, text: str) -> dict:
    """Approve, then claim, and do not open a journal row."""
    from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
    from kazsocial.modules.governor.ports import UseKind

    case = await _waiting_reply(ready, world, label, text)
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{case['request']}', '{world.member}', "
        "'approve', 'desk')"
    )
    decision = await world.governor.decide(world.ctx, ProposedAction(
        action="conversations.reply", account_id=case["account"],
        interaction_id=case["interaction"], person_id=case["person"], text=text,
        draft_id=case["draft"], draft_version=1,
    ), UseKind.MENTION)
    assert decision.outcome is GovernorOutcome.ALLOW
    await world.governor.permit(world.ctx, decision.id)
    assert await _effect_count(ready, case["interaction"]) == "0"
    claimed = await ready.migrator.fetch_text(
        "select (claimed_at is not null)::text from approval_requests "
        f"where id = '{case['request']}'"
    )
    assert claimed == "true"
    return case


async def _effect_count(ready, interaction) -> str:
    return str(await ready.migrator.fetch_text(
        "select count(*)::text from effect_journal "
        f"where idempotency_key = 'conversations.reply:{interaction}:1'"
    ))


_DM_TENANT = "00000000-0000-7000-8000-0000000001c1"
_DM_WORKSPACE = "00000000-0000-7000-8000-0000000001c2"


def test_a_private_send_addresses_only_the_author(ready: SimpleNamespace) -> None:
    """A draft that answers person A is not sent to person B, or from another account.

    The review's failure: ``send_private`` drops the account and accepts the
    caller's person. The network is then given person B's id. An opt-out on
    the author is refused before a permit, and a send that does not match
    leaves no journal row.
    """
    run(_private_author(ready))


def test_intake_keeps_one_thread_per_account_and_the_send_uses_it(ready: SimpleNamespace) -> None:
    """A private message stores a thread for that account, and the send uses it.

    The review's failure: the host never writes ``conversation_id``, so a
    conversation-role adapter cannot address the thread. Another account's
    thread with the same external id is not reused. Two connections inserting
    one thread leave one row; the second waits on the first's lock.
    """
    run(_private_thread(ready))


def test_a_closed_reply_window_needs_this_accounts_approved_template(ready: SimpleNamespace) -> None:
    """A free-form private send outside the window is refused before a permit.

    The review's failure: the shared reply window and the approved template
    are not checked. An unknown window refuses. An open window allows
    free text. A closed window allows only a template approved for this
    account. Another account's template does not.
    """
    run(_private_window(ready))


class _PrivateNet:
    """A network double. The role and the window flags are the test's."""

    def __init__(self, floors: tuple[str, ...]) -> None:
        self._floors = floors
        self.role = "person"
        self.reply_window = False
        self.approved_templates = False
        self.sent: list[tuple] = []

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("x.network"), private_messages=True,
            reply_window=self.reply_window, approved_templates=self.approved_templates,
        )

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def send_private(self, ctx, permit, account_id, target, content):
        del ctx, permit
        self.sent.append((str(account_id), str(target), content.text, content.template_id))
        return EffectResult(
            Outcome.DONE, content.extras["effect_id"], external_id=f"dm-{len(self.sent)}",
        )

    def network(self, network_id: str):
        del network_id
        return self

    def binding(self, network_id: str, action: str):
        del network_id
        if action == "conversations.send_private":
            return ("send_private", self.role)
        return ("reply", "in_reply_to")


class _Intake:
    def __init__(self, items) -> None:
        self.items = items

    def intake(self, network_id: str) -> str:
        del network_id
        return "polling"

    def network(self, network_id: str):
        del network_id
        return self

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        return FetchResult(interactions=tuple(self.items), cursor="dm-cursor")


class _NoFlow:
    async def run(self, ctx, interaction_id):
        del ctx, interaction_id
        raise PolicyRefused("No flow matches.", policy_id="flows.match")


async def _dm_org(ready: SimpleNamespace):
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_DM_TENANT}', 'dm-repair', 'DM', 'خاص', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_DM_WORKSPACE}', '{_DM_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    applied = await ready.migrator.fetch_text(
        "select count(*) from profile_modules "
        f"where tenant_id = '{_DM_TENANT}' and module_id = 'networks.x'"
    )
    if applied in (None, "", "0"):
        profiles = load_registered(ready.started.modules)
        sqls: list[str] = []
        apply_profile(
            profiles["profiles.personal"], profiles, ready.started.modules,
            ready.started.registries, _DM_TENANT, sqls.append,
        )
        await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(_DM_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="dm", workspace_id=UUID(_DM_WORKSPACE),
    )
    store = PostgresConversationStore(
        {"database": ready.app}, registries=ready.started.registries,
    )
    floors = tuple(
        entry.id for entry in ready.started.registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    net = _PrivateNet(floors)
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, net, _Rules(), ready.started.registries, ready.app,
    )
    flows = FlowService(
        PostgresFlowStore(config), store, ready.started.registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        net, adapters=net, modules=ready.started.modules,
    )
    return SimpleNamespace(ctx=ctx, store=store, net=net, flows=flows, governor=governor)


async def _dm_account(store, ctx, label: str, window: ReplyWindow = ReplyWindow.UNKNOWN):
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_DM_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-{label}-{uuid4().hex[:8]}",
        handle=label, status=AccountStatus.CONNECTED, connected_at=now, reply_window=window,
    ))
    return account_id, now


async def _dm_person(store, ctx, account_id, label: str, now: datetime):
    return await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"user-{label}-{uuid4().hex[:8]}", handle=label,
        first_seen=now, last_seen=now,
    ))


async def _dm_draft(store, ctx, account_id, interaction_id, text: str, now: datetime, *,
                    conversation_id=None, template_id=None, number: int = 1):
    draft_id = DraftId(new_id())
    extras = {} if template_id is None else {"template_id": str(template_id)}
    await store.create_draft(ctx, Draft(
        id=draft_id, account_id=account_id, action="conversations.send_private",
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction_id,
        conversation_id=conversation_id,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=number, text=text, language="en",
        written_at=now, by_agent=True, extras=extras,
    ))
    return draft_id


async def _dm_effects(ready, interaction_id, number: int = 1) -> str:
    return str(await ready.migrator.fetch_text(
        "select count(*)::text from effect_journal "
        f"where idempotency_key = 'conversations.send_private:{interaction_id}:{number}'"
    ))


async def _private_author(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "author")
    author = await _dm_person(world.store, world.ctx, account_id, "ann", now)
    other = await _dm_person(world.store, world.ctx, account_id, "boa", now)
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.private_message", external_id=f"dm-{uuid4().hex[:8]}",
        visibility=Visibility.PRIVATE, occurred_at=now, received_at=now, person_id=author,
        text="from ann", language="en", text_expires_at=now + timedelta(days=1),
    )
    await world.store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="intake", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (interaction,))
    draft_id = await _dm_draft(
        world.store, world.ctx, account_id, interaction.id, "note", now,
    )
    with pytest.raises(PolicyRefused) as mismatched:
        await world.flows.send_private(world.ctx, account_id, other, draft_id)
    assert mismatched.value.policy_id == "flows.send_private"
    assert world.net.sent == []
    assert await _dm_effects(ready, interaction.id) == "0"
    with pytest.raises(PolicyRefused) as wrong_account:
        await world.flows.send_private(world.ctx, ConnectedAccountId(new_id()), author, draft_id)
    assert wrong_account.value.policy_id == "flows.send_private"
    assert world.net.sent == []
    await ready.app.transaction(
        world.ctx, lambda session: session.execute(
            "update conv_people set tags = array['never_reply'] where id = %s", (author,),
        ),
    )
    with pytest.raises(PolicyRefused) as opted:
        await world.flows.send_private(world.ctx, account_id, author, draft_id)
    assert opted.value.policy_id == "conversations.floor.private_opt_out"
    assert world.net.sent == []
    assert await _dm_effects(ready, interaction.id) == "0"


async def _private_thread(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "thread")
    account = await world.store.get_account(world.ctx, account_id)
    other_id, _other_now = await _dm_account(world.store, world.ctx, "other-thread")
    foreign = new_id()
    await ready.migrator.execute(
        "insert into conv_threads (id, tenant_id, account_id, network, external_id, visibility, "
        "started_at, last_activity_at) values ("
        f"'{foreign}', '{_DM_TENANT}', '{other_id}', 'x.network', 'thread-a', 'private', "
        "now(), now())"
    )
    received = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.private_message", external_id=f"in-{uuid4().hex[:8]}",
        external_user_id=f"user-thread-{uuid4().hex[:8]}", occurred_at=now,
        visibility=Visibility.PRIVATE, text="on the thread", handle="ann",
        conversation_external_id="thread-a",
    )
    host = Host(_Intake((received,)), world.store, _NoFlow())
    await host.poll(world.ctx, account_id)
    row = await ready.app.transaction(
        world.ctx, lambda session: session.fetch_one(
            "select id, person_id, conversation_id from conv_interactions "
            "where external_id = %s",
            (received.external_id,),
        ),
    )
    assert row["conversation_id"] is not None
    assert str(row["conversation_id"]) != str(foreign)
    thread = await world.store.get_conversation(world.ctx, row["conversation_id"])
    assert thread.account_id == account_id
    assert thread.external_id == "thread-a"
    assert thread.visibility is Visibility.PRIVATE
    shared = await ready.migrator.fetch_text(
        "select count(*)::text from conv_threads "
        f"where tenant_id = '{_DM_TENANT}' and external_id = 'thread-a'"
    )
    assert shared == "2"
    bare = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.private_message", external_id=f"bare-{uuid4().hex[:8]}",
        external_user_id=received.external_user_id, occurred_at=now,
        visibility=Visibility.PRIVATE, text="no thread", handle="ann",
    )
    await Host(_Intake((bare,)), world.store, _NoFlow()).poll(world.ctx, account_id)
    bare_row = await ready.app.transaction(
        world.ctx, lambda session: session.fetch_one(
            "select id, person_id, conversation_id from conv_interactions "
            "where external_id = %s",
            (bare.external_id,),
        ),
    )
    assert bare_row["conversation_id"] is None
    world.net.role = "conversation"
    bare_draft = await _dm_draft(
        world.store, world.ctx, account_id, bare_row["id"], "nowhere", now,
    )
    with pytest.raises(PolicyRefused) as missing:
        await world.flows.send_private(world.ctx, account_id, bare_row["person_id"], bare_draft)
    assert missing.value.policy_id == "runtime.dispatch"
    assert world.net.sent == []
    assert await _dm_effects(ready, bare_row["id"]) == "0"
    draft_id = await _dm_draft(
        world.store, world.ctx, account_id, row["id"], "hello thread", now,
        conversation_id=row["conversation_id"],
    )
    result = await world.flows.send_private(world.ctx, account_id, row["person_id"], draft_id)
    assert result.outcome is Outcome.DONE
    assert world.net.sent == [(str(account_id), "thread-a", "hello thread", None)]
    await _one_thread_row(ready, world, account_id, now)


class _DisconnectingPoll:
    """A fetch that disconnects the account before it returns its batch."""

    def __init__(self, item, database, account_id) -> None:
        self.item = item
        self._database = database
        self._account = account_id

    def intake(self, network_id: str) -> str:
        del network_id
        return "polling"

    def network(self, network_id: str):
        del network_id
        return self

    async def fetch_new(self, ctx, account_id, cursor):
        del account_id, cursor

        async def work(session):
            await session.execute(
                "update conv_accounts set status = 'disconnected' where id = %s",
                (self._account,),
            )

        await self._database.transaction(ctx, work)
        return FetchResult(interactions=(self.item,), cursor="gone")


@pytest.mark.parametrize("route", ["fetch", "webhook"])
def test_a_removal_that_commits_first_wins_over_the_intake_write(
    ready: SimpleNamespace, route: str,
) -> None:
    """Two connections: a module removal commits while intake's write waits, and it refuses."""
    run(_removal_wins_the_intake_write(ready, route))


async def _removal_wins_the_intake_write(ready: SimpleNamespace, route: str) -> None:
    import psycopg

    from kazsocial.modules.profiles.services.profiles import load_registered, remove_module

    tenant, workspace = str(new_id()), str(new_id())
    ctx, store = await _skip_org(
        ready, tenant, workspace, "race-" + tenant.replace("-", "")[:12],
    )
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-race-{uuid4().hex[:8]}",
        handle="race", status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account = await store.get_account(ctx, account_id)
    external = f"race-gone-{uuid4().hex[:8]}"
    received = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.mention", external_id=external,
        external_user_id=f"user-{uuid4().hex[:8]}", occurred_at=now,
        visibility=Visibility.PUBLIC, text="after the removal", handle="race",
    )
    holder = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=False,
    )
    task = None
    committed = False
    try:
        await holder.execute(
            "select set_config('kazsocial.tenant_id', %s, true)", (tenant,),
        )
        await holder.execute(
            "select id from conv_accounts where id = %s for update", (account_id,),
        )
        if route == "fetch":
            host = Host(_Intake((received,)), store, _NoFlow())
            task = asyncio.create_task(host.poll(ctx, account_id))
        else:
            host = Host(_ReceivingWebhook((received,)), store, _NoFlow())
            task = asyncio.create_task(host.webhook(ctx, account_id, {}, b"{}"))
        waited = False
        for _ in range(200):
            waiting = await ready.migrator.fetch_text(
                "select count(*)::text from pg_stat_activity "
                "where wait_event_type = 'Lock' and query like '%%conv_accounts%%' "
                "and query like '%%for share%%'"
            )
            if waiting not in (None, "", "0"):
                waited = True
                break
            if task.done():
                break
            await asyncio.sleep(0.05)
        assert waited is True, "the intake write never waited on the account row"
        assert task.done() is False
        profiles = load_registered(ready.started.modules)
        sqls: list[str] = []
        remove_module(
            "networks.x", ready.started.modules, ready.started.registries, tenant,
            sqls.append,
        )
        for sql in sqls:
            await holder.execute(sql)
        await holder.commit()
        committed = True
        with pytest.raises(PolicyRefused) as refused:
            await asyncio.wait_for(task, 10)
        assert refused.value.policy_id == "runtime.intake"
    finally:
        if not committed:
            await holder.rollback()
        if task is not None and not task.done():
            task.cancel()
        await holder.close()
    stored = await ready.migrator.fetch_text(
        f"select count(*)::text from conv_interactions where external_id = '{external}'"
    )
    assert stored == "0"


@pytest.mark.parametrize("route", ["fetch", "webhook"])
def test_a_removal_cannot_commit_between_the_profile_read_and_the_intake_write(
    ready: SimpleNamespace, route: str,
) -> None:
    """Two connections: past its module read, intake holds the removal, so it cannot slip in."""
    run(_removal_waits_for_the_intake_profile_read(ready, route))


async def _removal_waits_for_the_intake_profile_read(
    ready: SimpleNamespace, route: str,
) -> None:
    import psycopg

    from kazsocial.modules.profiles.services.profiles import load_registered, remove_module

    tenant, workspace = str(new_id()), str(new_id())
    ctx, store = await _skip_org(
        ready, tenant, workspace, "read-race-" + tenant.replace("-", "")[:12],
    )
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-read-{uuid4().hex[:8]}",
        handle="read", status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account = await store.get_account(ctx, account_id)
    # The first pass stores the cursor row the second pass writes.
    await Host(_Intake(()), store, _NoFlow()).poll(ctx, account_id)
    external = f"read-race-{uuid4().hex[:8]}"
    received = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.mention", external_id=external,
        external_user_id=f"user-{uuid4().hex[:8]}", occurred_at=now,
        visibility=Visibility.PUBLIC, text="between the read and the write", handle="read",
    )
    holder = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=False,
    )
    remover_name = f"kazsocial-read-race-{uuid4().hex[:10]}"
    remover = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=False, application_name=remover_name,
    )
    task = None
    removal = None
    released = False
    removal_won = False
    try:
        await holder.execute("select set_config('kazsocial.tenant_id', %s, true)", (tenant,))
        await holder.execute(
            "select id from conv_intake_cursors "
            "where tenant_id = %s and account_id = %s for update",
            (tenant, account_id),
        )
        if route == "fetch":
            host = Host(_Intake((received,)), store, _NoFlow())
            task = asyncio.create_task(host.poll(ctx, account_id))
        else:
            host = Host(_ReceivingWebhook((received,)), store, _NoFlow())
            task = asyncio.create_task(host.webhook(ctx, account_id, {}, b"{}"))
        waited = False
        for _ in range(200):
            waiting = await ready.migrator.fetch_text(
                "select count(*)::text from pg_stat_activity "
                "where wait_event_type = 'Lock' and query like '%%conv_intake_cursors%%'"
            )
            if waiting not in (None, "", "0"):
                waited = True
                break
            if task.done():
                break
            await asyncio.sleep(0.05)
        assert waited is True, "the intake write never waited on the cursor row"
        assert task.done() is False
        await remover.execute("select set_config('kazsocial.tenant_id', %s, true)", (tenant,))
        sqls: list[str] = []
        remove_module(
            "networks.x", ready.started.modules, ready.started.registries, tenant,
            sqls.append,
        )

        async def remove_and_commit() -> None:
            for sql in sqls:
                await remover.execute(sql)
            await remover.commit()

        removal = asyncio.create_task(remove_and_commit())
        for _ in range(200):
            if removal.done():
                removal_won = True
                break
            blocking = await ready.migrator.fetch_text(
                "select count(*)::text from pg_stat_activity "
                f"where wait_event = 'advisory' and application_name = '{remover_name}'"
            )
            if blocking not in (None, "", "0"):
                break
            await asyncio.sleep(0.05)
        await holder.rollback()
        released = True
        await asyncio.wait_for(removal, 10)
        await asyncio.wait_for(task, 10)
    finally:
        if not released:
            await holder.rollback()
        if removal is not None and not removal.done():
            removal.cancel()
        if task is not None and not task.done():
            task.cancel()
        await holder.close()
        await remover.close()
    stored = await ready.migrator.fetch_text(
        f"select count(*)::text from conv_interactions where external_id = '{external}'"
    )
    if removal_won:
        assert stored == "0", "the intake stored an interaction after the module was removed"
    else:
        assert stored == "1", "the intake refused although it read the module before the removal"


class _PausingStore:
    """The real store, held at its first interaction read until the test releases it."""

    def __init__(self, inner, reached: asyncio.Event, release: asyncio.Event) -> None:
        self._inner = inner
        self._reached = reached
        self._release = release
        self._paused = False

    def __getattr__(self, name):
        return getattr(self._inner, name)

    async def get_interaction(self, ctx, interaction_id):
        if not self._paused:
            self._paused = True
            self._reached.set()
            await self._release.wait()
        return await self._inner.get_interaction(ctx, interaction_id)


def test_a_removal_after_the_units_account_check_wins_over_the_drain(
    ready: SimpleNamespace,
) -> None:
    """Two connections: the removal commits while the drain holds the claimed item."""
    run(_removal_wins_the_drain(ready))


async def _removal_wins_the_drain(ready: SimpleNamespace) -> None:
    import psycopg

    from kazsocial.modules.profiles.services.profiles import load_registered, remove_module
    from kazsocial.modules.runtime.services.worker import RuntimeWorker

    tenant, workspace = str(new_id()), str(new_id())
    ctx, store = await _skip_org(
        ready, tenant, workspace, "drain-race-" + tenant.replace("-", "")[:12],
    )
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-drain-{uuid4().hex[:8]}",
        handle="drain", status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account = await store.get_account(ctx, account_id)
    received = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.mention", external_id=f"drain-race-{uuid4().hex[:8]}",
        external_user_id=f"user-{uuid4().hex[:8]}", occurred_at=now,
        visibility=Visibility.PUBLIC, text="queued before the removal", handle="drain",
    )
    await Host(_Intake((received,)), store, _NoFlow()).poll(ctx, account_id)

    reached, release = asyncio.Event(), asyncio.Event()
    pausing = _PausingStore(store, reached, release)

    class _Flows:
        def __init__(self) -> None:
            self.ran: list = []

        async def _runs_for_interaction(self, ctx, interaction_id):
            del ctx, interaction_id
            return ()

        async def run(self, ctx, interaction_id):
            del ctx
            self.ran.append(interaction_id)

    flows = _Flows()
    worker = RuntimeWorker(Host(SimpleNamespace(), pausing, flows), flows)
    worker.wake(ctx, account_id)
    pass_task = asyncio.create_task(worker.pass_once())
    remover = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=False,
    )
    try:
        await asyncio.wait_for(reached.wait(), 10)
        await remover.execute("select set_config('kazsocial.tenant_id', %s, true)", (tenant,))
        sqls: list[str] = []
        remove_module(
            "networks.x", ready.started.modules, ready.started.registries, tenant,
            sqls.append,
        )
        for sql in sqls:
            await remover.execute(sql)
        await remover.commit()
        release.set()
        await asyncio.wait_for(pass_task, 20)
    finally:
        release.set()
        if not pass_task.done():
            pass_task.cancel()
            await asyncio.gather(pass_task, return_exceptions=True)
        await remover.close()
    assert flows.ran == [], "the drain handed work to a flow after the module was removed"


def test_a_removal_during_the_fetch_stores_nothing(ready: SimpleNamespace) -> None:
    """The account is read again after the awaited fetch, before anything is stored."""
    run(_removed_during_fetch(ready))


async def _removed_during_fetch(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "removed-fetch")
    account = await world.store.get_account(world.ctx, account_id)
    item = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.mention", external_id=f"gone-{uuid4().hex[:8]}",
        external_user_id="gone-person", occurred_at=now, visibility=Visibility.PUBLIC,
        text="hello", handle="gone",
    )
    host = Host(_DisconnectingPoll(item, ready.app, account_id), world.store, _NoFlow())
    assert await host.poll(world.ctx, account_id) == 0
    assert await ready.migrator.fetch_text(
        "select count(*)::text from conv_interactions "
        f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
    ) == "0"


class _BadWebhook:
    def __init__(self) -> None:
        self.received = 0

    def intake(self, network_id: str) -> str:
        del network_id
        return "webhook"

    def network(self, network_id: str):
        del network_id
        return self

    async def verify_webhook(self, headers, body) -> bool:
        del headers, body
        return False

    async def receive(self, headers, body):
        self.received += 1
        return ()


class _ResumeCounter:
    def __init__(self) -> None:
        self.calls = 0

    async def _resume_completed(self, ctx) -> None:
        del ctx
        self.calls += 1


def test_a_bad_webhook_does_not_resume_waiting_work(ready: SimpleNamespace) -> None:
    """Completion processing comes after the signature and operational checks."""
    run(_bad_webhook_no_resume(ready))


async def _bad_webhook_no_resume(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, _now = await _dm_account(world.store, world.ctx, "hook")
    flows, adapter = _ResumeCounter(), _BadWebhook()
    host = Host(adapter, world.store, flows)
    assert await host.webhook(world.ctx, account_id, {}, b"{}") == 0
    assert adapter.received == 0
    assert flows.calls == 0


def test_a_mixed_intake_batch_writes_nothing(ready: SimpleNamespace) -> None:
    """The whole batch is checked before any person or thread is stored.

    The review's failure: a valid first item wrote its person and thread before
    a wrong-account second item was refused. A kind of another network is
    refused too, not stored on this account.
    """
    run(_mixed_intake_batch(ready))


async def _mixed_intake_batch(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "mixed")
    account = await world.store.get_account(world.ctx, account_id)

    def item(kind: str, label: str, external_account: str | None = None) -> ReceivedInteraction:
        return ReceivedInteraction(
            network=NetworkId("x.network"),
            external_account_id=external_account or account.external_id,
            kind=kind, external_id=f"mixed-{label}-{uuid4().hex[:8]}",
            external_user_id=f"mixed-person-{label}", occurred_at=now,
            visibility=Visibility.PUBLIC, text="hello", handle=label,
            conversation_external_id=f"mixed-thread-{label}",
        )

    async def counts() -> tuple[str, str, str]:
        return (
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_people "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_threads "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_interactions "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
        )

    before = await counts()
    for batch in (
        (item("conversations.mention", "ok"), item("conversations.mention", "wrong", "other")),
        (item("conversations.mention", "ok2"), item("instagram.comment", "foreign")),
    ):
        with pytest.raises(PolicyRefused):
            await Host(_Intake(batch), world.store, _NoFlow()).poll(world.ctx, account_id)
        assert await counts() == before


def test_a_mixed_webhook_batch_writes_nothing(ready: SimpleNamespace) -> None:
    """Second 32 on the webhook route: the whole batch is checked before any write."""
    run(_mixed_webhook_batch(ready))


async def _mixed_webhook_batch(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "hook-mixed")
    account = await world.store.get_account(world.ctx, account_id)

    def item(label: str, external_account: str | None = None) -> ReceivedInteraction:
        return ReceivedInteraction(
            network=NetworkId("x.network"),
            external_account_id=external_account or account.external_id,
            kind="conversations.mention", external_id=f"hook-{label}-{uuid4().hex[:8]}",
            external_user_id=f"hook-person-{label}", occurred_at=now,
            visibility=Visibility.PUBLIC, text="hello", handle=label,
            conversation_external_id=f"hook-thread-{label}",
        )

    async def counts() -> tuple[str, str]:
        return (
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_people "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_interactions "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
        )

    before = await counts()
    with pytest.raises(PolicyRefused):
        await Host(
            _ReceivingWebhook((item("ok"), item("wrong", "other"))), world.store, _NoFlow(),
        ).webhook(world.ctx, account_id, {}, b"{}")
    assert await counts() == before


class _ReceivingWebhook:
    """A webhook adapter that reports whatever batch the test gives it."""

    def __init__(self, items) -> None:
        self.items = items

    def intake(self, network_id: str) -> str:
        del network_id
        return "webhook"

    def network(self, network_id: str):
        del network_id
        return self

    async def verify_webhook(self, headers, body) -> bool:
        del headers, body
        return True

    async def receive(self, headers, body):
        del headers, body
        return tuple(self.items)


def test_a_failed_intake_write_leaves_no_person_or_thread(ready: SimpleNamespace) -> None:
    """Third 35: people, threads, interactions, work and cursor are one transaction."""
    run(_intake_is_one_transaction(ready))


async def _intake_is_one_transaction(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "one-tx")
    account = await world.store.get_account(world.ctx, account_id)

    async def counts() -> tuple[str, str, str]:
        return (
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_people "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_threads "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
            await ready.migrator.fetch_text(
                "select count(*)::text from conv_interactions "
                f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}'"
            ),
        )

    before = await counts()
    tag = uuid4().hex[:8]
    bad = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.mention", external_id=f"one-tx-{tag}",
        external_user_id=f"one-tx-person-{tag}", occurred_at=now,
        visibility=Visibility.PUBLIC, text="bad text", handle="one-tx",
        conversation_external_id=f"one-tx-thread-{tag}",
    )
    # The interaction's insert fails, after the person and the thread are written.
    # A NUL in the text used to do this; intake removes it now.
    await ready.migrator.execute(
        f"create function kazsocial_test_fail_{tag}() returns trigger language plpgsql as "
        "$$ begin raise exception 'made-up write failure'; end $$"
    )
    await ready.migrator.execute(
        f"create trigger one_tx_{tag} before insert on conv_interactions for each row "
        f"when (new.external_id = 'one-tx-{tag}') execute function kazsocial_test_fail_{tag}()"
    )
    try:
        with pytest.raises(Exception, match="made-up write failure"):
            await Host(_Intake((bad,)), world.store, _NoFlow()).poll(world.ctx, account_id)
    finally:
        await ready.migrator.execute(f"drop trigger one_tx_{tag} on conv_interactions")
        await ready.migrator.execute(f"drop function kazsocial_test_fail_{tag}()")
    assert await counts() == before


def test_the_host_stores_the_platforms_reply_window(ready: SimpleNamespace) -> None:
    """An inbound message's reply-window expiry reaches the thread and the send check.

    The intake contract could not carry it, so the private eligibility decision
    never saw the platform's actual window. An open window sends; an expired one
    is refused before a permit.
    """
    run(_reply_window_from_intake(ready))


async def _reply_window_from_intake(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    world.net.reply_window = True
    account_id, now = await _dm_account(
        world.store, world.ctx, "window-intake", ReplyWindow.TIMED,
    )
    account = await world.store.get_account(world.ctx, account_id)
    for label, ends in (
        ("open", now + timedelta(hours=1)),
        ("expired", now - timedelta(hours=1)),
    ):
        received = ReceivedInteraction(
            network=NetworkId("x.network"), external_account_id=account.external_id,
            kind="conversations.private_message", external_id=f"window-{label}-{uuid4().hex[:8]}",
            external_user_id=f"user-window-{label}", occurred_at=now,
            visibility=Visibility.PRIVATE, text="hi", handle="ann",
            conversation_external_id=f"thread-{label}", reply_window_ends_at=ends,
        )
        await Host(_Intake((received,)), world.store, _NoFlow()).poll(world.ctx, account_id)
        interaction = await ready.app.transaction(
            world.ctx, lambda session, external=received.external_id: session.fetch_one(
                "select id, person_id, conversation_id from conv_interactions "
                "where external_id = %s",
                (external,),
            ),
        )
        thread = await world.store.get_conversation(world.ctx, interaction["conversation_id"])
        assert thread.reply_window_ends_at is not None
        assert (thread.reply_window_ends_at > now) is (label == "open")
        draft = await _dm_draft(
            world.store, world.ctx, account_id, interaction["id"], f"note {label}", now,
            conversation_id=interaction["conversation_id"],
        )
        if label == "open":
            result = await world.flows.send_private(
                world.ctx, account_id, interaction["person_id"], draft,
            )
            assert result.outcome is Outcome.DONE
        else:
            with pytest.raises(PolicyRefused) as closed:
                await world.flows.send_private(
                    world.ctx, account_id, interaction["person_id"], draft,
                )
            assert closed.value.policy_id == "conversations.floor.reply_window"


async def _one_thread_row(ready, world, account_id, now) -> None:
    """Two connections insert one thread. The second blocks until the first commits."""
    import psycopg

    external = f"race-{uuid4().hex[:8]}"
    held = new_id()
    dsn = ready.vault._values[_APP_REF]
    holder = await psycopg.AsyncConnection.connect(dsn, autocommit=False)
    task = None
    committed = False
    try:
        await holder.execute(
            "select set_config('kazsocial.tenant_id', %s, true)", (_DM_TENANT,),
        )
        await holder.execute(
            "insert into conv_threads (id, tenant_id, account_id, network, external_id, "
            "visibility, started_at, last_activity_at) values (%s, %s, %s, 'x.network', %s, "
            "'private', now(), now())",
            (held, _DM_TENANT, account_id, external),
        )
        task = asyncio.create_task(world.store.upsert_conversation(world.ctx, Conversation(
            id=ConversationId(new_id()), account_id=account_id, network=NetworkId("x.network"),
            external_id=external, visibility=Visibility.PRIVATE, started_at=now,
            last_activity_at=now,
        )))
        seen = False
        for _ in range(50):
            waiting = await ready.migrator.fetch_text(
                "select count(*)::text from pg_stat_activity "
                "where wait_event_type = 'Lock' and query like '%%conv_threads%%'"
            )
            if waiting not in (None, "", "0"):
                seen = True
                break
            if task.done():
                break
            await asyncio.sleep(0.05)
        assert seen is True
        assert task.done() is False
        await holder.commit()
        committed = True
        found = await asyncio.wait_for(task, 10)
    finally:
        if not committed:
            await holder.rollback()
        if task is not None and not task.done():
            task.cancel()
        await holder.close()
    assert str(found) == str(held)
    count = await ready.migrator.fetch_text(
        "select count(*)::text from conv_threads "
        f"where tenant_id = '{_DM_TENANT}' and account_id = '{account_id}' "
        f"and external_id = '{external}'"
    )
    assert count == "1"


async def _private_window(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    world.net.reply_window = True
    world.net.approved_templates = True
    account_id, now = await _dm_account(world.store, world.ctx, "window")
    person = await _dm_person(world.store, world.ctx, account_id, "win", now)
    interaction = await _window_interaction(world, account_id, person, now, None)
    draft_id = await _dm_draft(
        world.store, world.ctx, account_id, interaction.id, "free", now,
    )
    with pytest.raises(PolicyRefused) as unknown:
        await world.flows.send_private(world.ctx, account_id, person, draft_id)
    assert unknown.value.policy_id == "conversations.floor.reply_window"
    assert world.net.sent == []
    assert await _dm_effects(ready, interaction.id) == "0"

    await ready.app.transaction(
        world.ctx, lambda session: session.execute(
            "update conv_accounts set reply_window = 'timed' where id = %s", (account_id,),
        ),
    )
    open_end = now + timedelta(hours=1)
    open_interaction = await _window_interaction(world, account_id, person, now, open_end)
    open_draft = await _dm_draft(
        world.store, world.ctx, account_id, open_interaction.id, "inside", now,
        conversation_id=open_interaction.conversation_id,
    )
    opened = await world.flows.send_private(world.ctx, account_id, person, open_draft)
    assert opened.outcome is Outcome.DONE
    author = await world.store.get_person(world.ctx, person)
    assert world.net.sent[-1][1] == author.external_user_id
    assert world.net.sent[-1][3] is None

    past = now - timedelta(minutes=1)
    closed = await _window_interaction(world, account_id, person, now, past)
    closed_draft = await _dm_draft(
        world.store, world.ctx, account_id, closed.id, "late", now,
        conversation_id=closed.conversation_id,
    )
    before = len(world.net.sent)
    with pytest.raises(PolicyRefused) as late:
        await world.flows.send_private(world.ctx, account_id, person, closed_draft)
    assert late.value.policy_id == "conversations.floor.reply_window"
    assert len(world.net.sent) == before
    assert await _dm_effects(ready, closed.id) == "0"

    foreign_account, _foreign_now = await _dm_account(world.store, world.ctx, "tpl-other")
    foreign_template = new_id()
    own_template = new_id()
    await ready.migrator.execute(
        "insert into conv_message_templates (id, tenant_id, account_id, network, external_id, "
        "name, language, status, approved_at, body) values "
        f"('{foreign_template}', '{_DM_TENANT}', '{foreign_account}', 'x.network', "
        f"'tpl-foreign-{uuid4().hex[:6]}', 'other', 'en', 'approved', now(), 'late'), "
        f"('{own_template}', '{_DM_TENANT}', '{account_id}', 'x.network', "
        f"'tpl-own-{uuid4().hex[:6]}', 'own', 'en', 'approved', now(), 'late')"
    )
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=closed_draft, number=2, text="late", language="en",
        written_at=now, by_agent=True, extras={"template_id": str(foreign_template)},
    ))
    with pytest.raises(PolicyRefused) as foreign:
        await world.flows.send_private(world.ctx, account_id, person, closed_draft)
    assert foreign.value.policy_id == "conversations.floor.reply_window"
    assert len(world.net.sent) == before
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=closed_draft, number=3, text="late", language="en",
        written_at=now, by_agent=True, extras={"template_id": str(own_template)},
    ))
    sent = await world.flows.send_private(world.ctx, account_id, person, closed_draft)
    assert sent.outcome is Outcome.DONE
    assert str(world.net.sent[-1][3]) == str(own_template)


async def _window_interaction(world, account_id, person, now, ends):
    thread_id = None
    if ends is not None:
        thread_id = ConversationId(new_id())
        await world.store.upsert_conversation(world.ctx, Conversation(
            id=thread_id, account_id=account_id, network=NetworkId("x.network"),
            external_id=f"win-{uuid4().hex[:8]}", visibility=Visibility.PRIVATE,
            started_at=now, last_activity_at=now, reply_window_ends_at=ends,
        ))
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.private_message", external_id=f"win-{uuid4().hex[:8]}",
        visibility=Visibility.PRIVATE, occurred_at=now, received_at=now, person_id=person,
        text="window", language="en", conversation_id=thread_id,
        text_expires_at=now + timedelta(days=1),
    )
    await world.store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream=f"win-{uuid4().hex[:8]}",
        receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
    ), (interaction,))
    return await world.store.get_interaction(world.ctx, interaction.id)


def test_a_committed_cursor_cannot_skip_unfinished_work(ready: SimpleNamespace) -> None:
    """Ten messages commit with the cursor. The model fails on the first.

    The review's failure: the other nine were stored under ids the replay
    never looks up, so the advanced cursor skips them for good.
    """
    run(_cursor_does_not_skip(ready))


def test_two_workers_claim_each_unfinished_interaction_once(ready: SimpleNamespace) -> None:
    """Two polls of one batch overlap. Each stored interaction is handed once."""
    run(_cursor_claim_race(ready))


class _RepeatBatch:
    def __init__(self, items, cursor: str) -> None:
        self.items = items
        self.cursor = cursor
        self.seen: list = []

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id
        self.seen.append(cursor)
        return FetchResult(interactions=tuple(self.items), cursor=self.cursor)


class _FailOnce:
    """The first hand is the model failure. Later hands succeed."""

    def __init__(self) -> None:
        self.calls: list = []
        self.failed = False

    async def run(self, ctx, interaction_id):
        del ctx
        self.calls.append(interaction_id)
        if not self.failed:
            self.failed = True
            raise RuntimeError("model failed")
        return interaction_id


class _FailOnceLocked(_FailOnce):
    def __init__(self, dsn: str) -> None:
        super().__init__()
        self._dsn = dsn
        self.in_send = asyncio.Event()
        self.release = asyncio.Event()
        self._conn = None

    async def run(self, ctx, interaction_id):
        self.calls.append(interaction_id)
        if not self.failed:
            self.failed = True
            import psycopg

            self._conn = await psycopg.AsyncConnection.connect(self._dsn, autocommit=True)
            await self._conn.execute(f"select pg_advisory_lock({_CURSOR_LOCK})")
            self.in_send.set()
            await self.release.wait()
            await self._conn.execute(f"select pg_advisory_unlock({_CURSOR_LOCK})")
            await self._conn.close()
            raise RuntimeError("model failed")
        del ctx
        return interaction_id


def _ten(external_account: str, now: datetime) -> tuple[ReceivedInteraction, ...]:
    return tuple(
        ReceivedInteraction(
            network=NetworkId("x.network"), external_account_id=external_account,
            kind="conversations.mention", external_id=f"m-{number:02d}",
            external_user_id=f"user-{number:02d}", occurred_at=now,
            visibility=Visibility.PUBLIC, text=f"message {number}", handle=f"h{number}",
        )
        for number in range(10)
    )


async def _skip_org(ready: SimpleNamespace, tenant: str, workspace: str, slug: str):
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', '{slug}', 'Skip', 'تجاوز', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    applied = await ready.migrator.fetch_text(
        "select count(*) from profile_modules "
        f"where tenant_id = '{tenant}' and module_id = 'networks.x'"
    )
    if applied in (None, "", "0"):
        profiles = load_registered(ready.started.modules)
        sqls: list[str] = []
        apply_profile(
            profiles["profiles.personal"], profiles, ready.started.modules,
            ready.started.registries, tenant, sqls.append,
        )
        await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=slug, workspace_id=UUID(workspace),
    )
    store = PostgresConversationStore(
        {"database": ready.app}, registries=ready.started.registries,
    )
    return ctx, store


async def _stored_ids(ready, ctx, account) -> dict[str, object]:
    rows = await ready.app.transaction(
        ctx, lambda session: session.fetch_all(
            "select external_id, id from conv_interactions where account_id = %s "
            "order by external_id",
            (account,),
        ),
    )
    return {str(row["external_id"]): row["id"] for row in rows}


async def _work_status(ready, ctx, account) -> dict[str, str]:
    rows = await ready.app.transaction(
        ctx, lambda session: session.fetch_all(
            "select i.external_id, w.status from conv_intake_work w "
            "join conv_interactions i on i.id = w.interaction_id "
            "where w.account_id = %s",
            (account,),
        ),
    )
    return {str(row["external_id"]): str(row["status"]) for row in rows}


async def _cursor_does_not_skip(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _SKIP_TENANT, _SKIP_WORKSPACE, "skip-cursor")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-skip", handle="skip",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    batch = _ten("acct-skip", now)
    flows = _FailOnce()
    host = Host(_Registry(_RepeatBatch(batch, "past-10")), store, flows)
    await host.poll(ctx, account)
    handed = await _work(ctx, host, flows)
    stored = await _stored_ids(ready, ctx, account)
    assert handed == 9
    assert len(stored) == 10
    assert flows.calls[0] == stored["m-00"]
    assert set(flows.calls[1:]) == {stored[f"m-{number:02d}"] for number in range(1, 10)}
    status = await _work_status(ready, ctx, account)
    assert status["m-00"] == "pending"
    assert all(status[f"m-{number:02d}"] == "done" for number in range(1, 10))
    cursor = await ready.migrator.fetch_text(
        "select cursor from conv_intake_cursors "
        f"where tenant_id = '{_SKIP_TENANT}' and account_id = '{account}'"
    )
    assert cursor == "past-10"
    # The first delay is one second. Nine hands on a busy computer can take longer,
    # so the test reads the stored delay, then holds the row's time still.
    delayed = await ready.migrator.fetch_text(
        "select (next_attempt_at > updated_at)::text from conv_intake_work "
        f"where tenant_id = '{_SKIP_TENANT}' and status = 'pending'"
    )
    assert delayed == "true", "a failed row carries no retry delay"
    await ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = now() + interval '1 hour' "
        f"where tenant_id = '{_SKIP_TENANT}' and status = 'pending'"
    )
    await host.poll(ctx, account)
    assert await _work(ctx, host, flows) == 0, "a failed row waits for its retry delay"
    await ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = now() - interval '1 second' "
        "where status = 'pending'"
    )
    replayed = await _work(ctx, host, flows)
    assert replayed == 1
    assert flows.calls[-1] == stored["m-00"]
    assert len(await _stored_ids(ready, ctx, account)) == 10
    assert (await _work_status(ready, ctx, account))["m-00"] == "done"
    quiet = _Flows()
    empty = Host(_Registry(_RepeatBatch((), "past-10")), store, quiet)
    assert await empty.poll(ctx, account) == 0
    await _work(ctx, empty, quiet)
    assert quiet.ran == []


async def _cursor_claim_race(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _SKIP_RACE_TENANT, _SKIP_RACE_WORKSPACE, "skip-race")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-race-skip", handle="race",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    batch = _ten("acct-race-skip", now)
    flows = _FailOnceLocked(ready.vault._values[_APP_REF])
    host = Host(_Registry(_RepeatBatch(batch, "race-past")), store, flows)
    barrier = asyncio.Barrier(2)

    async def poll():
        await barrier.wait()
        await host.poll(ctx, account)
        return await _work(ctx, host, flows)

    first = asyncio.create_task(poll())
    second = asyncio.create_task(poll())
    try:
        await _wait_for_overlap(flows, first, second)
        if flows.in_send.is_set():
            import psycopg

            conn = await psycopg.AsyncConnection.connect(flows._dsn, autocommit=True)
            try:
                got = (await (await conn.execute(
                    f"select pg_try_advisory_lock({_CURSOR_LOCK})"
                )).fetchone())[0]
                assert got is False
            finally:
                await conn.close()
    finally:
        flows.release.set()
        await asyncio.gather(first, second)
    stored = await _stored_ids(ready, ctx, account)
    assert len(stored) == 10
    assert set(flows.calls) <= set(stored.values())
    await host.poll(ctx, account)
    await ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = now() - interval '1 second' "
        "where status = 'pending'"
    )
    await _work(ctx, host, flows)
    counts: dict[object, int] = {}
    for item_id in flows.calls:
        counts[item_id] = counts.get(item_id, 0) + 1
    assert set(counts) == set(stored.values())
    assert sorted(counts.values()) == [1] * 9 + [2]
    assert all(value == "done" for value in (await _work_status(ready, ctx, account)).values())
    cursor = await ready.migrator.fetch_text(
        "select cursor from conv_intake_cursors "
        f"where tenant_id = '{_SKIP_RACE_TENANT}' and account_id = '{account}'"
    )
    assert cursor == "race-past"


_READ_TENANT = "00000000-0000-7000-8000-0000000001e1"
_READ_WORKSPACE = "00000000-0000-7000-8000-0000000001e2"
_ZERO_TENANT = "00000000-0000-7000-8000-0000000001e3"
_ZERO_WORKSPACE = "00000000-0000-7000-8000-0000000001e4"
_CAP_TENANT = "00000000-0000-7000-8000-0000000001e5"
_CAP_WORKSPACE = "00000000-0000-7000-8000-0000000001e6"
_REL_TENANT = "00000000-0000-7000-8000-0000000001e7"
_REL_WORKSPACE = "00000000-0000-7000-8000-0000000001e8"


def test_a_read_clears_private_text_after_its_expiry(ready: SimpleNamespace) -> None:
    """A private row with no consent stays readable after expiry until something updates it.

    The review's failure: the guard runs on insert and update only. Time passing
    is not an update, so a later read still returns the text.
    """
    run(_read_clears_expired(ready))


def test_the_cleanup_job_clears_only_expired_text_without_consent(ready: SimpleNamespace) -> None:
    """The scheduled clear removes expired private text that nobody has read.

    Consent, a public row and an expiry that has not passed stay. A second
    pass clears nothing.
    """
    run(_job_clears_expired(ready))


def test_the_composition_clears_an_expired_private_text(ready: SimpleNamespace) -> None:
    """Second 16: the real composition, started against Postgres, clears the text."""
    run(_composition_clears(ready))


async def _composition_clears(ready: SimpleNamespace) -> None:
    from kazsocial.composition import RuntimeNeeds, build_runtime
    from kazsocial.modules.security.adapters.http import PinnedHttpClient

    ctx, store = await _skip_org(ready, _READ_TENANT, _READ_WORKSPACE, "keep-read")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-compose-{uuid4().hex[:6]}",
        handle="compose", status=AccountStatus.CONNECTED, connected_at=now,
    ))
    external = f"compose-{uuid4().hex[:8]}"
    interaction_id = await _private_intake(store, ctx, account, external, "private words", now)
    await _age_private_text(ready, interaction_id)
    assert (await _stored_row(ready, ctx, external))["text"] == "private words"

    # The whole runtime from the supported composition. No reply is drafted,
    # so the model is never asked; the worker's housekeeping is what runs.
    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries,
        modules=ready.started.modules, secrets=ready.vault,
        models=SimpleNamespace(), policies=_Rules(), moderation=_Rules(),
        http=PinnedHttpClient(), allow_private=True,
    ))
    await runtime.start()
    try:
        deadline = asyncio.get_running_loop().time() + 60
        while True:
            row = await _stored_row(ready, ctx, external)
            if row["text"] == "":
                break
            assert asyncio.get_running_loop().time() < deadline, (
                "the started composition did not clear the expired private text"
            )
            await asyncio.sleep(0.1)
    finally:
        await runtime.stop()


def test_immediate_removal_stores_the_interaction_and_not_the_text(ready: SimpleNamespace) -> None:
    """A cap of 0 days is immediate removal. Intake must not fail by asking for one day."""
    run(_immediate_removal(ready))


def test_the_expiry_is_the_organisations_cap(ready: SimpleNamespace) -> None:
    """A cap of 7 days keeps temporary text for 7 days, not a fixed day."""
    run(_cap_is_seven_days(ready))


def test_handling_and_refusal_release_private_text(ready: SimpleNamespace) -> None:
    """A handled or refused private interaction drops its text. A model failure keeps it.

    The retry still has the words. A public row is not released.
    """
    run(_release_after_handling(ready))


def test_two_reads_of_one_expired_row_clear_it_once(ready: SimpleNamespace) -> None:
    """Two connections read one expired row. The second waits on the first's lock.

    Both finish, and the text is gone.
    """
    run(_two_reads_clear(ready))


class _Boom:
    async def run(self, ctx, interaction_id):
        del ctx, interaction_id
        raise RuntimeError("model failed")


class _RefuseFlow:
    async def run(self, ctx, interaction_id):
        del ctx, interaction_id
        raise PolicyRefused(
            "No flow matches this interaction. لا تدفق يطابق هذا التفاعل.",
            policy_id="flows.match",
        )


async def _set_days(ready: SimpleNamespace, tenant: str, days: int) -> None:
    await ready.migrator.execute(
        "insert into tenant_settings (id, tenant_id, key, value) values "
        f"('{new_id()}', '{tenant}', 'conversations.private_text.max_days', to_jsonb({int(days)})) "
        "on conflict (tenant_id, key) do update set value = excluded.value"
    )


async def _stored_row(ready, ctx, external_id: str):
    return await ready.app.transaction(
        ctx, lambda session: session.fetch_one(
            "select id, text, text_expires_at from conv_interactions where external_id = %s",
            (external_id,),
        ),
    )


async def _age_private_text(ready: SimpleNamespace, interaction_id) -> None:
    await ready.migrator.execute(
        "alter table conv_interactions disable trigger conv_interactions_private_text"
    )
    try:
        await ready.migrator.execute(
            "update conv_interactions set text_expires_at = now() - interval '1 minute' "
            f"where id = '{interaction_id}'"
        )
    finally:
        await ready.migrator.execute(
            "alter table conv_interactions enable trigger conv_interactions_private_text"
        )


async def _private_intake(store, ctx, account_id, external_id: str, text: str, now: datetime, *,
                          consent=None, public: bool = False):
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention" if public else "conversations.private_message",
        external_id=external_id,
        visibility=Visibility.PUBLIC if public else Visibility.PRIVATE,
        occurred_at=now, received_at=now, text=text, language="en",
        text_expires_at=None if public else now + timedelta(days=1),
        consent_record_id=consent,
    )
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream=f"keep-{external_id}",
        receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
    ), (interaction,))
    return interaction.id


async def _read_clears_expired(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _READ_TENANT, _READ_WORKSPACE, "keep-read")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-read", handle="read",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    external = f"secret-{uuid4().hex[:8]}"
    interaction_id = await _private_intake(store, ctx, account, external, "secret words", now)
    before = await _stored_row(ready, ctx, external)
    assert before["text"] == "secret words"
    await _age_private_text(ready, interaction_id)
    aged = await _stored_row(ready, ctx, external)
    assert aged["text"] == "secret words"
    found = await store.get_interaction(ctx, interaction_id)
    assert found.text == ""
    after = await _stored_row(ready, ctx, external)
    assert after["text"] == ""


async def _job_clears_expired(ready: SimpleNamespace) -> None:
    from kazsocial.modules.conversations.services.private import PrivateTextService

    ctx, store = await _skip_org(ready, _READ_TENANT, _READ_WORKSPACE, "keep-read")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-job-{uuid4().hex[:6]}", handle="job",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account, network=NetworkId("x.network"),
        external_user_id=f"user-job-{uuid4().hex[:6]}", handle="ann",
        first_seen=now, last_seen=now,
    ))
    consent = new_id()
    await ready.migrator.execute(
        f"update conv_people set subject_key_hash = decode('01020304', 'hex') where id = '{person}'"
    )
    await ready.migrator.execute(
        "insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, purpose, "
        "granted) values ("
        f"'{consent}', '{_READ_TENANT}', 'audience_person', decode('01020304', 'hex'), "
        "'store_private_text', true)"
    )
    expired = f"exp-{uuid4().hex[:8]}"
    kept = f"consent-{uuid4().hex[:8]}"
    fresh = f"fresh-{uuid4().hex[:8]}"
    public = f"pub-{uuid4().hex[:8]}"
    expired_id = await _private_intake(store, ctx, account, expired, "secret words", now)
    consented = Interaction(
        id=InteractionId(new_id()), account_id=account, network=NetworkId("x.network"),
        kind="conversations.private_message", external_id=kept, visibility=Visibility.PRIVATE,
        occurred_at=now, received_at=now, person_id=person, text="kept words", language="en",
        text_expires_at=now + timedelta(days=1), consent_record_id=consent,
    )
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account, stream=f"keep-{kept}",
        receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
    ), (consented,))
    await _private_intake(store, ctx, account, fresh, "still kept", now)
    await _private_intake(store, ctx, account, public, "public words", now, public=True)
    await _age_private_text(ready, expired_id)
    await _age_private_text(ready, consented.id)
    cleared = await PrivateTextService(store).clear_expired_private_text(ctx)
    assert cleared == 1
    assert (await _stored_row(ready, ctx, expired))["text"] == ""
    assert (await _stored_row(ready, ctx, kept))["text"] == "kept words"
    assert (await _stored_row(ready, ctx, fresh))["text"] == "still kept"
    assert (await _stored_row(ready, ctx, public))["text"] == "public words"
    assert await PrivateTextService(store).clear_expired_private_text(ctx) == 0
    await store.release_interaction_text(ctx, consented.id)
    assert (await _stored_row(ready, ctx, kept))["text"] == "kept words"
    fresh_row = await _stored_row(ready, ctx, fresh)
    await store.release_interaction_text(ctx, fresh_row["id"])
    assert (await _stored_row(ready, ctx, fresh))["text"] == ""


async def _poll_private(ready, ctx, store, account, text: str, flows):
    account_row = await store.get_account(ctx, account)
    external = f"in-{uuid4().hex[:8]}"
    item = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account_row.external_id,
        kind="conversations.private_message", external_id=external,
        external_user_id=f"user-{uuid4().hex[:6]}", occurred_at=datetime.now(timezone.utc),
        visibility=Visibility.PRIVATE, text=text, handle="ann",
    )
    host = Host(_Registry(_RepeatBatch((item,), f"cur-{external}")), store, flows)
    await host.poll(ctx, account)
    await _work(ctx, host, flows)
    return await _stored_row(ready, ctx, external)


async def _immediate_removal(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _ZERO_TENANT, _ZERO_WORKSPACE, "keep-zero")
    await _set_days(ready, _ZERO_TENANT, 0)
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-zero", handle="zero",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    row = await _poll_private(ready, ctx, store, account, "do not keep", _Boom())
    assert row is not None
    assert row["text"] == ""


async def _cap_is_seven_days(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _CAP_TENANT, _CAP_WORKSPACE, "keep-cap")
    await _set_days(ready, _CAP_TENANT, 7)
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-cap", handle="cap",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    row = await _poll_private(ready, ctx, store, account, "for a week", _Boom())
    assert row["text"] == "for a week"
    expires = row["text_expires_at"]
    assert expires > datetime.now(timezone.utc) + timedelta(days=6)
    assert expires <= datetime.now(timezone.utc) + timedelta(days=7)


async def _release_after_handling(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _REL_TENANT, _REL_WORKSPACE, "keep-rel")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-rel", handle="rel",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account_row = await store.get_account(ctx, account)
    private_id = f"rel-{uuid4().hex[:8]}"
    public_id = f"pub-{uuid4().hex[:8]}"
    moment = datetime.now(timezone.utc)
    private = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account_row.external_id,
        kind="conversations.private_message", external_id=private_id,
        external_user_id="user-rel", occurred_at=moment, visibility=Visibility.PRIVATE,
        text="temporary", handle="ann",
    )
    public = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account_row.external_id,
        kind="conversations.mention", external_id=public_id,
        external_user_id="user-rel-pub", occurred_at=moment, visibility=Visibility.PUBLIC,
        text="visible", handle="bob",
    )
    flows = _Flows()
    host = Host(_Registry(_RepeatBatch((private, public), "rel-1")), store, flows)
    await host.poll(ctx, account)
    assert await _work(ctx, host, flows) == 2
    assert (await _stored_row(ready, ctx, private_id))["text"] == ""
    assert (await _stored_row(ready, ctx, public_id))["text"] == "visible"
    refused = await _poll_private(ready, ctx, store, account, "refused words", _RefuseFlow())
    assert refused["text"] == ""
    failed = await _poll_private(ready, ctx, store, account, "retry words", _Boom())
    assert failed["text"] == "retry words"


async def _two_reads_clear(ready: SimpleNamespace) -> None:
    import psycopg

    ctx, store = await _skip_org(ready, _READ_TENANT, _READ_WORKSPACE, "keep-read")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-race-{uuid4().hex[:6]}",
        handle="race", status=AccountStatus.CONNECTED, connected_at=now,
    ))
    external = f"race-{uuid4().hex[:8]}"
    interaction_id = await _private_intake(store, ctx, account, external, "race words", now)
    await _age_private_text(ready, interaction_id)
    dsn = ready.vault._values[_APP_REF]
    holder = await psycopg.AsyncConnection.connect(dsn, autocommit=False)
    task = None
    committed = False
    try:
        await holder.execute("select set_config('kazsocial.tenant_id', %s, true)", (_READ_TENANT,))
        await holder.execute(
            "select id from conv_interactions where id = %s for update", (interaction_id,),
        )
        task = asyncio.create_task(store.get_interaction(ctx, interaction_id))
        seen = False
        for _ in range(50):
            waiting = await ready.migrator.fetch_text(
                "select count(*)::text from pg_stat_activity "
                "where wait_event_type = 'Lock' and query like '%%kazsocial_read_interaction_text%%'"
            )
            if waiting not in (None, "", "0"):
                seen = True
                break
            if task.done():
                break
            await asyncio.sleep(0.05)
        assert seen is True
        assert task.done() is False
        await holder.commit()
        committed = True
        found = await asyncio.wait_for(task, 10)
    finally:
        if not committed:
            await holder.rollback()
        if task is not None and not task.done():
            task.cancel()
        await holder.close()
    assert found.text == ""
    assert (await _stored_row(ready, ctx, external))["text"] == ""


_RECON_LOCK = 14001417
_RECON_WRITE_LOCK = 14001418


def test_another_account_cannot_reconcile_this_effect(ready: SimpleNamespace) -> None:
    """A check for account B must not be written onto account A's effect.

    The review's failure: the caller supplies the network, the account and
    the effect id separately, and the journal update does not ask who owns
    the row. The two calls run together. The rightful check is inside the
    network call, held there, while the other account's check runs.
    """
    run(_other_account_does_not_land(ready))


def test_another_network_or_effect_is_not_recorded(ready: SimpleNamespace) -> None:
    """A different network, or a result that names another effect, writes nothing."""
    run(_other_network_or_effect(ready))


def test_a_completed_effect_is_not_reconciled_again(ready: SimpleNamespace) -> None:
    """A late check does not replace a finished effect, its publication or its run."""
    run(_completed_effect_stays(ready))


def test_two_reconciliations_leave_one_consistent_record(ready: SimpleNamespace) -> None:
    """Two checks of one unresolved effect. One transition, and the records agree.

    Both calls pass the network check before either writes. The first update
    waits on a lock the test holds, so the second is in the database at the
    same time. The publication and the run match whichever check won.
    """
    run(_one_consistent_reconciliation(ready))


class _HeldReconcile:
    """Returns one result. When holding, the call waits on an advisory lock."""

    def __init__(
        self, dsn: str, *, hold: bool = False, outcome=Outcome.DONE,
        external="landed", effect_id=None,
    ) -> None:
        self._dsn = dsn
        self.hold = hold
        self.outcome = outcome
        self.external = external
        self.effect_id = effect_id
        self.calls: list[tuple] = []

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx
        self.calls.append((str(account_id), effect_id))
        if self.hold:
            import psycopg

            conn = await psycopg.AsyncConnection.connect(self._dsn, autocommit=True)
            try:
                await conn.execute(f"select pg_advisory_lock({_RECON_LOCK})")
                await conn.execute(f"select pg_advisory_unlock({_RECON_LOCK})")
            finally:
                await conn.close()
        named = effect_id if self.effect_id is None else self.effect_id
        return EffectResult(self.outcome, named, external_id=self.external)


class _SplitReconcile:
    """Two callers each get a different result, and neither returns first."""

    def __init__(self) -> None:
        self.calls: list[int] = []
        self.barrier = asyncio.Barrier(2)

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id
        slot = len(self.calls)
        self.calls.append(slot)
        await self.barrier.wait()
        if slot == 0:
            return EffectResult(Outcome.DONE, effect_id, external_id="landed-a")
        return EffectResult(Outcome.REFUSED, effect_id, external_id="landed-b")


async def _reconcile_org(ready: SimpleNamespace, label: str):
    tenant = str(uuid4())
    workspace = str(uuid4())
    slug = "r" + uuid4().hex[:8]
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', '{slug}', 'Reconcile', 'مصالحة', 'individual')"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=label, workspace_id=UUID(workspace),
    )
    config = {"database": ready.app}
    store = PostgresConversationStore(config, registries=ready.started.registries)
    now = datetime.now(timezone.utc)
    account_a = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(workspace)),
        network=NetworkId("x.network"), external_id=f"a-{label}-{uuid4().hex[:8]}", handle=f"a-{label}",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account_b = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(workspace)),
        network=NetworkId("whatsapp.network"), external_id=f"b-{label}-{uuid4().hex[:8]}",
        handle=f"b-{label}",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    interaction = str(uuid4())
    await ready.migrator.execute(
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
        "external_id, visibility, occurred_at, received_at, text) values ("
        f"'{interaction}', '{tenant}', '{account_a}', 'x.network', 'conversations.mention', "
        f"'post-{label}', 'public', now(), now(), '')"
    )
    effects = EffectService(
        PostgresEffectJournal(config), PostgresKillSwitch(config), None,
    )
    flows = FlowService(
        PostgresFlowStore(config), store, ready.started.registries, None, effects,
    )
    return SimpleNamespace(
        ctx=ctx, tenant=tenant, store=store, effects=effects, flows=flows,
        account_a=account_a, account_b=account_b, interaction=interaction, now=now,
    )


async def _plant_effect(ready, world, *, status: str, external: str | None, publication: str, run: str):
    """One interaction, so two planted effects do not share the answer index."""
    effect = str(uuid4())
    interaction = str(uuid4())
    publication_id = str(uuid4())
    answer = str(uuid4())
    run_id = str(uuid4())
    external_sql = "null" if external is None else f"'{external}'"
    await ready.migrator.execute(
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
        "external_id, visibility, occurred_at, received_at, text) values ("
        f"'{interaction}', '{world.tenant}', '{world.account_a}', 'x.network', "
        f"'conversations.mention', 'post-{effect}', 'public', now(), now(), '')"
    )
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, workspace_id, kind, target, "
        "idempotency_key, request_digest, status, summary, external_id) values ("
        f"'{effect}', '{world.tenant}', '{world.ctx.workspace_id}', 'conversations.reply', "
        f"'{world.account_a}', 'key-{effect}', 'digest', '{status}', 'a reply', {external_sql})"
    )
    await ready.migrator.execute(
        "insert into conv_publications (id, tenant_id, account_id, action, state, "
        "effect_id, external_id) values ("
        f"'{publication_id}', '{world.tenant}', '{world.account_a}', 'conversations.reply', "
        f"'{publication}', '{effect}', {external_sql})"
    )
    await ready.migrator.execute(
        "insert into flow_answers (id, tenant_id, account_id, post_key, effect_id) values ("
        f"'{answer}', '{world.tenant}', '{world.account_a}', 'post-{effect}', '{effect}')"
    )
    await ready.migrator.execute(
        "insert into flow_runs (id, tenant_id, action_id, status, ask_kind, "
        "interaction_id, account_id, answer_id) values ("
        f"'{run_id}', '{world.tenant}', 'flows.answer', '{run}', 'question', "
        f"'{interaction}', '{world.account_a}', '{answer}')"
    )
    return SimpleNamespace(effect=effect, run=run_id)


async def _effect_view(ready, world, planted):
    effect = planted.effect
    status = await ready.migrator.fetch_text(
        f"select status from effect_journal where id = '{effect}'"
    )
    external = await ready.migrator.fetch_text(
        f"select external_id from effect_journal where id = '{effect}'"
    )
    publication = await ready.migrator.fetch_text(
        f"select state from conv_publications where effect_id = '{effect}'"
    )
    published_as = await ready.migrator.fetch_text(
        f"select external_id from conv_publications where effect_id = '{effect}'"
    )
    run = await ready.migrator.fetch_text(
        f"select status from flow_runs where id = '{planted.run}'"
    )
    return status, external, publication, published_as, run


def _host(world, adapter) -> Host:
    return Host(_Registry(adapter), world.store, world.flows, world.effects)


async def _other_account_does_not_land(ready: SimpleNamespace) -> None:
    import psycopg

    world = await _reconcile_org(ready, "other")
    planted = await _plant_effect(
        ready, world, status="unknown", external=None,
        publication="outcome_unknown", run="unknown",
    )
    effect = planted.effect
    adapter = _HeldReconcile(ready.vault._values[_APP_REF], hold=True)
    host = _host(world, adapter)
    holder = await psycopg.AsyncConnection.connect(ready.vault._values[_APP_REF], autocommit=True)
    await holder.execute(f"select pg_advisory_lock({_RECON_LOCK})")
    right = asyncio.create_task(host.settle(world.ctx, "x.network", world.account_a, UUID(effect)))
    wrong = asyncio.create_task(
        host.settle(world.ctx, "whatsapp.network", world.account_b, UUID(effect)),
    )
    try:
        await _wait_until_wrong_or_both(holder, wrong)
        assert wrong.done()
        assert isinstance(wrong.exception(), PolicyRefused)
        assert await _lock_waiters(holder, _RECON_LOCK) == 1
        assert (await _effect_view(ready, world, planted))[0] == "unknown"
    finally:
        await holder.execute(f"select pg_advisory_unlock({_RECON_LOCK})")
        await holder.close()
        await asyncio.gather(right, wrong, return_exceptions=True)
    assert adapter.calls == [(str(world.account_a), UUID(effect))]
    status, external, publication, published_as, run = await _effect_view(ready, world, planted)
    assert status == "reconciled_done"
    assert external == "landed"
    assert publication == "published"
    assert published_as == "landed"
    assert run == "done"


async def _wait_until_wrong_or_both(holder, wrong) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 15
    while loop.time() < deadline:
        waiters = await _lock_waiters(holder, _RECON_LOCK)
        if wrong.done() and waiters >= 1:
            return
        if waiters >= 2:
            return
        await asyncio.sleep(0.02)
    raise AssertionError("the two reconciliations did not overlap")


async def _lock_waiters(conn, key: int) -> int:
    row = await (await conn.execute(
        "select count(*) from pg_locks where locktype = 'advisory' "
        f"and classid = 0 and objid = {int(key)} and not granted"
    )).fetchone()
    return int(row[0])


async def _other_network_or_effect(ready: SimpleNamespace) -> None:
    world = await _reconcile_org(ready, "foreign")
    networked = await _plant_effect(
        ready, world, status="unknown", external=None,
        publication="outcome_unknown", run="unknown",
    )
    named = await _plant_effect(
        ready, world, status="unknown", external=None,
        publication="outcome_unknown", run="unknown",
    )
    journaled = await _plant_effect(
        ready, world, status="unknown", external=None,
        publication="outcome_unknown", run="unknown",
    )
    other_network = _HeldReconcile(ready.vault._values[_APP_REF], external="from-other")
    with pytest.raises(PolicyRefused):
        await _host(world, other_network).settle(
            world.ctx, "whatsapp.network", world.account_a, UUID(networked.effect),
        )
    assert other_network.calls == []
    assert (await _effect_view(ready, world, networked))[0] == "unknown"

    foreign = _HeldReconcile(
        ready.vault._values[_APP_REF], external="foreign", effect_id=uuid4(),
    )
    with pytest.raises(PolicyRefused):
        await _host(world, foreign).settle(
            world.ctx, "x.network", world.account_a, UUID(named.effect),
        )
    assert len(foreign.calls) == 1
    assert (await _effect_view(ready, world, named))[:2] == ("unknown", "")

    with pytest.raises(PolicyRefused):
        await world.effects.record_reconciliation(
            world.ctx, UUID(journaled.effect),
            EffectResult(Outcome.DONE, uuid4(), external_id="service-foreign"),
            checked_by="unit", account_id=world.account_a,
        )
    with pytest.raises(PolicyRefused):
        await world.effects.record_reconciliation(
            world.ctx, UUID(journaled.effect),
            EffectResult(Outcome.DONE, UUID(journaled.effect), external_id="from-b"),
            checked_by="unit", account_id=world.account_b,
        )
    assert (await _effect_view(ready, world, journaled))[:2] == ("unknown", "")


async def _completed_effect_stays(ready: SimpleNamespace) -> None:
    world = await _reconcile_org(ready, "done")
    planted = await _plant_effect(
        ready, world, status="done", external="landed",
        publication="published", run="done",
    )
    late = _HeldReconcile(
        ready.vault._values[_APP_REF], outcome=Outcome.REFUSED, external="late",
    )
    record = await _host(world, late).settle(
        world.ctx, "x.network", world.account_a, UUID(planted.effect),
    )
    assert late.calls == []
    assert record.status is EffectStatus.DONE
    assert (await _effect_view(ready, world, planted)) == (
        "done", "landed", "published", "landed", "done",
    )


async def _one_consistent_reconciliation(ready: SimpleNamespace) -> None:
    import psycopg

    world = await _reconcile_org(ready, "pair")
    planted = await _plant_effect(
        ready, world, status="unknown", external=None,
        publication="outcome_unknown", run="unknown",
    )
    effect = planted.effect
    adapter = _SplitReconcile()
    host = _host(world, adapter)
    holder = await psycopg.AsyncConnection.connect(ready.vault._values[_REF], autocommit=True)
    await holder.execute(f"select pg_advisory_lock({_RECON_WRITE_LOCK})")
    await ready.migrator.execute(
        "create or replace function kazsocial_test_hold_reconcile() returns trigger "
        "language plpgsql as $$ begin "
        f"perform pg_advisory_lock({_RECON_WRITE_LOCK}); "
        f"perform pg_advisory_unlock({_RECON_WRITE_LOCK}); return new; end $$"
    )
    await ready.migrator.execute(
        "drop trigger if exists kazsocial_test_hold_reconcile on effect_journal"
    )
    await ready.migrator.execute(
        "create trigger kazsocial_test_hold_reconcile before update on effect_journal "
        "for each row execute function kazsocial_test_hold_reconcile()"
    )
    first = asyncio.create_task(host.settle(world.ctx, "x.network", world.account_a, UUID(effect)))
    second = asyncio.create_task(host.settle(world.ctx, "x.network", world.account_a, UUID(effect)))
    try:
        await _wait_for_lock_waiters(holder, _RECON_WRITE_LOCK, 1)
        assert first.done() is False
        assert second.done() is False
        await holder.execute(f"select pg_advisory_unlock({_RECON_WRITE_LOCK})")
        await asyncio.gather(first, second)
    finally:
        await holder.execute(f"select pg_advisory_unlock({_RECON_WRITE_LOCK})")
        if not first.done() or not second.done():
            await asyncio.gather(first, second, return_exceptions=True)
        await ready.migrator.execute(
            "drop trigger if exists kazsocial_test_hold_reconcile on effect_journal"
        )
        await ready.migrator.execute("drop function if exists kazsocial_test_hold_reconcile()")
        await holder.close()
    assert len(adapter.calls) == 2
    status, external, publication, published_as, run = await _effect_view(ready, world, planted)
    assert external in ("landed-a", "landed-b")
    assert published_as == external
    if status == "reconciled_done":
        assert publication == "published"
        assert run == "done"
    else:
        assert status == "reconciled_absent"
        assert publication == "failed"
        assert run == "refused"
    late = _HeldReconcile(
        ready.vault._values[_APP_REF], outcome=Outcome.DONE, external="after",
    )
    await _host(world, late).settle(world.ctx, "x.network", world.account_a, UUID(effect))
    assert late.calls == []
    again = await _effect_view(ready, world, planted)
    assert again == (status, external, publication, published_as, run)


async def _draft_only(store, ctx, account_id, text: str, now: datetime) -> DraftId:
    draft_id = DraftId(new_id())
    await store.create_draft(ctx, Draft(
        id=draft_id, account_id=account_id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=now,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text=text, language="en", written_at=now,
        by_agent=True,
    ))
    return draft_id


def test_an_inconsistent_batch_is_refused_before_any_write(ready: SimpleNamespace) -> None:
    """The review's failure: another network and an unregistered kind were stored.

    Host checked only the external account id, wrote the account's network over
    the reported one, accepted any kind, and silently skipped an item for
    another account. Each item is refused explicitly, and nothing is written.
    """
    run(_inconsistent_batch(ready))


async def _inconsistent_batch(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "inbound")
    account = await world.store.get_account(world.ctx, account_id)

    def item(**changes):
        values = dict(
            network=NetworkId("x.network"), external_account_id=account.external_id,
            kind="conversations.mention", external_id=f"bad-{uuid4().hex[:8]}",
            external_user_id=f"user-{uuid4().hex[:8]}", occurred_at=now,
            visibility=Visibility.PUBLIC, text="hello", handle="ann",
        )
        values.update(changes)
        return ReceivedInteraction(**values)

    cases = (
        item(network=NetworkId("other.network")),
        item(kind="unregistered.kind"),
        item(external_account_id="another-account"),
        item(visibility="public"),
    )
    for received in cases:
        flows = _Flows()
        host = Host(_Intake((received,)), world.store, flows)
        with pytest.raises((PolicyRefused, RefusedBeforeEffect)):
            await host.poll(world.ctx, account_id)
        assert flows.ran == []
        assert await _inbound_rows(ready, world, account_id) == (0, 0)

    with pytest.raises((PolicyRefused, RefusedBeforeEffect)):
        await world.store.advance_intake(world.ctx, IntakeCursor(
            id=new_id(), account_id=account_id, stream="intake",
            receive_via=IntakeReceive.POLLING, cursor="bad", last_polled_at=now,
        ), (Interaction(
            id=InteractionId(new_id()), account_id=account_id,
            network=NetworkId("other.network"), kind="conversations.mention",
            external_id=f"bad-store-{uuid4().hex[:8]}", visibility=Visibility.PUBLIC,
            occurred_at=now, received_at=now, text="hello",
        ),))
    assert await _inbound_rows(ready, world, account_id) == (0, 0)


async def _inbound_rows(ready: SimpleNamespace, world, account_id) -> tuple[int, int]:
    async def work(session):
        people = await session.fetch_value(
            "select count(*) from conv_people where account_id = %s", (account_id,),
        )
        interactions = await session.fetch_value(
            "select count(*) from conv_interactions where account_id = %s", (account_id,),
        )
        return int(people), int(interactions)

    return await ready.app.transaction(world.ctx, work)


def test_a_deleted_person_does_not_regain_handle_history(ready: SimpleNamespace) -> None:
    """The review's failure: a redelivered event wrote the deleted handle again.

    The database blanks the person's handle and clears its history, but the
    Python upsert inserted the incoming handle into ``conv_handles`` on its
    own. History is written from the stored identity, and the table refuses
    it while the person's tombstone applies.
    """
    run(_deleted_person_handle(ready))


async def _deleted_person_handle(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    account_id, now = await _dm_account(world.store, world.ctx, "tombstone")
    person_id = await world.store.upsert_person(world.ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id="gone-person", handle="old-name", first_seen=now, last_seen=now,
    ))
    assert await _handle_history(ready, world, person_id) == ["old-name"]
    await ready.migrator.execute(
        "insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject, "
        f"kind, network_at) values ('{new_id()}', '{_DM_TENANT}', '{account_id}', "
        "'gone-person', 'person', 'deleted', now())"
    )
    assert await _handle_history(ready, world, person_id) == []
    again = NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id="gone-person", handle="old-name", first_seen=now, last_seen=now,
    )
    await world.store.observe_person(world.ctx, again)
    await world.store.upsert_person(world.ctx, again)
    assert await _handle_history(ready, world, person_id) == []
    with pytest.raises(Exception, match="handle history"):
        await ready.app.transaction(world.ctx, lambda session: session.execute(
            "insert into conv_handles (id, tenant_id, person_id, handle, seen_from) "
            "values (%s, %s, %s, 'old-name', now())",
            (new_id(), UUID(_DM_TENANT), person_id),
        ))
    await ready.migrator.execute(
        "update conv_network_deletions set lifted_at = now() where external_id = 'gone-person'"
    )
    # Only an observation dated after the deletion writes a name again.
    after = datetime.fromisoformat(await ready.migrator.fetch_text(
        "select (network_at + interval '1 second')::text from conv_network_deletions "
        "where external_id = 'gone-person'"
    ))
    await world.store.observe_person(world.ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id="gone-person", handle="new-name", first_seen=after, last_seen=after,
    ))
    assert await _handle_history(ready, world, person_id) == ["new-name"]


async def _handle_history(ready: SimpleNamespace, world, person_id) -> list[str]:
    async def work(session):
        rows = await session.fetch_all(
            "select handle from conv_handles where person_id = %s order by created_at, handle",
            (person_id,),
        )
        return [str(row["handle"]) for row in rows]

    return await ready.app.transaction(world.ctx, work)


_LINK_TENANT = "00000000-0000-7000-8000-0000000001e1"
_LINK_WORKSPACE = "00000000-0000-7000-8000-0000000001e2"


def test_a_reviewer_beyond_the_first_page_still_gets_a_card(ready: SimpleNamespace) -> None:
    """The review's failure: 200 old links filled the page and the reviewer was dropped.

    The desk read one page of 200 links and filtered by connection afterwards.
    The eligible links are asked of the database for this connection, so every
    one of them is a recipient.
    """
    run(_recipients_not_omitted(ready))


async def _recipients_not_omitted(ready: SimpleNamespace) -> None:
    world = await _link_world(ready)
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id, "
        "external_chat_id, verified_at, created_at) select gen_random_uuid(), "
        f"'{_LINK_TENANT}', '{world.member}', '{world.other}', 'old-' || n, 'chat-' || n, "
        "now(), now() - interval '1 day' + n * interval '1 second' "
        "from generate_series(1, 200) n"
    )
    ours = new_id()
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id, "
        "external_chat_id, verified_at, created_at) values "
        f"('{ours}', '{_LINK_TENANT}', '{world.member}', '{world.connection}', "
        "'staff-card', 'chat-card', now(), now())"
    )
    links = await world.desk._links(world.ctx)
    assert [str(link.id) for link in links] == [str(ours)]
    assert links[0].direct_chat_id == "chat-card"


def test_ordinary_text_does_not_use_up_linking_attempts(ready: SimpleNamespace) -> None:
    """The review's failure: five ordinary messages permanently blocked linking.

    Every non-button text counted as an attempt. Only an explicit linking
    request (a code, or /link with a code) takes one.
    """
    run(_ordinary_text_keeps_attempts(ready))


async def _ordinary_text_keeps_attempts(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind

    world = await _link_world(ready)
    message = IncomingMessage(
        kind=MessageKind.TEXT, chat_id="chat", chat_type=ChatType.DIRECT,
        sender_id="sender-text", external_id=new_id(), received_at=datetime.now(timezone.utc),
        text="hello, how are you?",
    )
    for _ in range(5):
        await world.desk._link(world.ctx, world.desk.connection, message)
    assert await world.store.take_attempt(world.ctx, "channel.telegram", "sender-text") is True


def test_an_attempt_window_resets_and_a_verified_link_clears_it(ready: SimpleNamespace) -> None:
    """The review's failure: the attempt counter had no expiry and no reset.

    A sender is blocked for a bounded window, not forever, and a verified
    link clears the count.
    """
    run(_attempt_window(ready))


async def _attempt_window(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.ports import ChatType

    world = await _link_world(ready)
    for _ in range(5):
        assert await world.store.take_attempt(world.ctx, "channel.telegram", "sender-win") is True
    assert await world.store.take_attempt(world.ctx, "channel.telegram", "sender-win") is False
    await ready.migrator.execute(
        "update channel_link_attempts set window_started_at = now() - interval '1 hour' "
        "where chat_user_id = 'sender-win'"
    )
    assert await world.store.take_attempt(world.ctx, "channel.telegram", "sender-win") is True
    code = (await world.store.issue_code(
        world.ctx, world.member, "channel.telegram", world.connection,
    )).code
    for _ in range(4):
        await world.store.take_attempt(world.ctx, "channel.telegram", "sender-link")
    linked = await world.store.redeem_code(
        world.ctx, world.connection, code, "sender-link", ChatType.DIRECT, "sender-link",
    )
    assert linked is not None
    assert await _attempts(ready, world, "sender-link") == 0


async def _attempts(ready: SimpleNamespace, world, chat_user_id: str) -> int:
    async def work(session):
        return await session.fetch_value(
            "select coalesce(max(attempts), 0) from channel_link_attempts "
            "where tenant_id = %s and chat_user_id = %s",
            (world.ctx.tenant_id, chat_user_id),
        )

    return int(await ready.app.transaction(world.ctx, work))


async def _link_world(ready: SimpleNamespace):
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChannelConnection
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_LINK_TENANT}', 'linkdesk', 'Link', 'ربط', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_LINK_WORKSPACE}', '{_LINK_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    user, member = new_id(), new_id()
    email = f"link-{uuid4().hex[:8]}@madeup.test"
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{email}', '{email}', 'Link') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{_LINK_TENANT}', '{user}', 'active', 'Link') on conflict (id) do nothing"
    )
    connection, other = new_id(), new_id()
    run_id = uuid4().hex[:6]
    for item, name in ((connection, f"desk-{run_id}"), (other, f"old-{run_id}")):
        await ready.migrator.execute(
            "insert into channel_connections (id, tenant_id, kind, name, status) values "
            f"('{item}', '{_LINK_TENANT}', 'channel.telegram', '{name}', 'disabled') "
            "on conflict (id) do nothing"
        )
    ctx = Context(
        tenant_id=TenantId(UUID(_LINK_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="links", workspace_id=UUID(_LINK_WORKSPACE),
    )
    store = PostgresChannelLinks({"database": ready.app})
    desk = ApprovalDesk(
        ready.app, None, None, None, links=store, registries=ready.started.registries,
    )
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
    )
    return SimpleNamespace(
        ctx=ctx, store=store, desk=desk, member=member, connection=connection, other=other,
    )


def test_a_card_is_localised_and_falls_back_to_text_decisions(ready: SimpleNamespace) -> None:
    """The review's failure: English labels, no fallback, buttons on a buttonless app.

    An Arabic connection gets an Arabic card, a chat app without buttons gets
    none and a text fallback, and a text decision is read in both languages.
    """
    from kazsocial.kernel.i18n import Locale
    from kazsocial.modules.channels.ports import Capability
    from kazsocial.modules.channels.services.desk import (
        approval_card, channel_capabilities, decision_command,
    )

    card_id = new_id()
    arabic = approval_card("نص الرد", card_id, Locale.AR, buttons=False)
    assert arabic.locale is Locale.AR
    assert arabic.title == "اعتمد الرد"
    assert arabic.buttons == ()
    assert str(card_id) in arabic.text_fallback
    assert "موافقة" in arabic.text_fallback and "رفض" in arabic.text_fallback
    english = approval_card("reply text", card_id, Locale.EN)
    assert [button.label for button in english.buttons] == ["Approve", "Reject"]
    assert decision_command(f"موافقة {card_id}") == ("approve", str(card_id))
    assert decision_command(f"رفض {card_id}") == ("reject", str(card_id))
    assert decision_command(f"approve {card_id}") == ("approve", str(card_id))
    assert decision_command("hello, how are you?") is None
    assert decision_command("approve not-a-card") is None
    assert Capability.BUTTONS in channel_capabilities("channel.telegram")
    assert Capability.BUTTONS not in channel_capabilities("channel.email")


def test_a_text_decision_decides_like_a_button_press(ready: SimpleNamespace) -> None:
    """A text decision goes through the same linked-member check as a button.

    The review's failure: a buttonless app was sent a card with buttons, and
    no text ever decided it. The Arabic words with the card id decide it, and
    an unlinked sender cannot.
    """
    run(_text_decision(ready))


async def _text_decision(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.i18n import Locale
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import (
        ChannelConnection, ChatType, IncomingMessage, MessageKind,
    )
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    ctx, store = await _access_world(ready)
    member = await _member(ready, _ACCESS_TENANT, f"text-decide-{uuid4().hex[:6]}")
    role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_ACCESS_TENANT}', 'text-reviewer-{uuid4().hex[:6]}', "
        "'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_ACCESS_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_ACCESS_TENANT}', '{member}', '{role}', 'tenant')"
    )
    hook, connection, link = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_ACCESS_TENANT}', 'text-hook', 'channel') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, signing_secret_ref_id, "
        f"status) values ('{connection}', '{_ACCESS_TENANT}', 'channel.telegram', "
        f"'text-desk-{str(connection)[:8]}', '{hook}', 'active')"
    )
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id, "
        "external_chat_id, verified_at) values "
        f"('{link}', '{_ACCESS_TENANT}', '{member}', '{connection}', 'user-text', "
        "'chat-text', now())"
    )
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-text-{uuid4().hex[:8]}", handle="text",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    draft_id = await _draft_only(store, ctx, account_id, "Decide by text.", now)
    cards = []
    for status, text, sender in (
        ("accepted", "موافقة", "user-text"), ("pending", "موافقة", "stranger"),
    ):
        request, card = new_id(), new_id()
        await ready.migrator.execute(
            "insert into approval_requests (id, tenant_id, workspace_id, subject_type, "
            "subject_id, draft_id, draft_version, requested_by_kind, required_approvals, "
            "expires_at, summary, action, subject_digest, account_id) values ("
            f"'{request}', '{_ACCESS_TENANT}', '{_ACCESS_WORKSPACE}', 'thread', '{new_id()}', "
            f"'{draft_id}', 1, 'agent', 1, now() + interval '1 day', 'waiting', "
            f"'conversations.reply', 'digest', '{account_id}')"
        )
        await ready.migrator.execute(
            "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
            "member_id, draft_id, draft_version, channel, expires_at) values ("
            f"'{card}', '{_ACCESS_TENANT}', '{request}', '{link}', '{member}', "
            f"'{draft_id}', 1, 'channel.telegram', now() + interval '1 day')"
        )
        cards.append((status, card, text, sender))
    ready.vault._values[f"secret://{hook}"] = "text-secret"

    vault = ready.vault

    class _Channel:
        card = None
        config = {"secrets": vault}

        async def verify_webhook(self, headers, body, secret):
            del headers, body
            return secret == "text-secret"

        async def parse_webhook(self, headers, body):
            del headers, body
            return (IncomingMessage(
                kind=MessageKind.TEXT, chat_id="chat-text", chat_type=ChatType.DIRECT,
                sender_id=self.card[3], external_id=str(new_id()),
                received_at=datetime.now(timezone.utc), text=f"{self.card[2]} {self.card[1]}",
            ),)

    channel = _Channel()
    desk = ApprovalDesk(
        ready.app, channel, None, None,
        links=PostgresChannelLinks({"database": ready.app}),
        registries=ready.started.registries,
    )
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="text-desk", adapter="channel.telegram",
        secret_refs={"webhook_secret": f"secret://{hook}"}, default_locale=Locale.AR,
    )
    for expected, card, text, sender in cards:
        channel.card = (expected, card, text, sender)
        await desk.receive(ctx, {"X-Telegram-Bot-Api-Secret-Token": "text-secret"}, b"{}")
        stored = await ready.migrator.fetch_text(
            f"select status from channel_approval_cards where id = '{card}'"
        )
        assert stored == expected


_ACTION_TENANT = "00000000-0000-7000-8000-0000000002a1"
_ACTION_WORKSPACE = "00000000-0000-7000-8000-0000000002a2"


class _Liker:
    """An outside module's adapter: it answers the floors and records each like."""

    def __init__(self, floors: tuple[str, ...]) -> None:
        self._floors = floors
        self.liked: list[tuple[str, str]] = []

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def like(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, account_id
        assert permit is not None
        self.liked.append((in_reply_to, content.text))
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="liked-1")


class _Drafting:
    async def draft_reply(self, ctx, request):
        del ctx, request
        return SimpleNamespace(text="A liked reply.", language="en")


def _outside_action(base):
    """The built-in registries plus one outside module's action declarations."""
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.options import Option
    from kazsocial.kernel.registry import Declaration, Registered, Registries

    kind = Declaration("placeext.like", Bilingual("Like a post", "إعجاب بمنشور"))
    option = Option(
        "placeext.like.option", "placeext", Bilingual("Like a post", "إعجاب بمنشور"),
        "py:test_runtime_repair:_Liker", action="placeext.like",
    )
    return Registries((
        *base.entries,
        Registered(RegistryKind.ACTION_KINDS, kind.id, "placeext", kind),
        Registered(RegistryKind.PUBLIC_ACTIONS, kind.id, "placeext", kind),
        Registered(RegistryKind.FLOW_ACTIONS, kind.id, "placeext", kind),
        Registered(RegistryKind.OPTIONS, option.id, "placeext", option),
    ))


def test_an_outside_modules_own_action_runs_through_the_flow(
    ready: SimpleNamespace, base_rules: None,
) -> None:
    """A module outside the repository declares an action kind, and it dispatches.

    The review's failure: the flow service maps only the two shared flow
    actions, so a module's own action has no working entry point.
    """
    run(_outside_action_send(ready))


async def _outside_action_send(ready: SimpleNamespace) -> None:
    from kazsocial.modules.profiles.services.profiles import install_rules
    from kazsocial.modules.runtime.services.registry import AdapterRegistry

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_ACTION_TENANT}', 'outside-action', 'Outside action', 'إجراء خارجي', "
        "'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_ACTION_WORKSPACE}', '{_ACTION_TENANT}', 'home', 'Home', 'البيت') "
        "on conflict (id) do nothing"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules, ready.started.registries,
        _ACTION_TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    await ready.migrator.execute(
        "update tenant_settings set value = '\"none\"'::jsonb "
        f"where tenant_id = '{_ACTION_TENANT}' and key = 'governor.public_approval'"
    )
    await ready.migrator.execute(
        "insert into profile_modules (id, tenant_id, module_id, enabled) values "
        f"('{new_id()}', '{_ACTION_TENANT}', 'placeext', true)"
    )
    await ready.migrator.execute(
        "insert into profile_options (id, tenant_id, option_id, enabled) values "
        f"('{new_id()}', '{_ACTION_TENANT}', 'placeext.like.option', true)"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(_ACTION_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="outside-action", workspace_id=WorkspaceId(UUID(_ACTION_WORKSPACE)),
    )
    registries = _outside_action(ready.started.registries)
    await ready.migrator.execute(install_rules(registries, ready.started.modules))
    store = PostgresConversationStore({"database": ready.app}, registries=registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_ACTION_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-outside-{uuid4().hex[:8]}", handle="outside",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id="person-outside", handle="sam", first_seen=now, last_seen=now,
    ))
    interaction_id = InteractionId(new_id())
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_id, account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id="post-outside", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    ),))
    floors = tuple(
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    liker = _Liker(floors)
    adapters = AdapterRegistry(
        {"x.network": liker}, {},
        {"x.network": (("placeext.like", "like", "in_reply_to"),)},
        {"x.network": "polling"},
    )
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, liker, _Rules(), registries, ready.app, adapters,
    )
    flows = FlowService(
        PostgresFlowStore(config), store, registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        liker, _Drafting(), adapters=adapters,
    )
    await flows._store.create_flow(ctx, Flow(
        id=FlowId(new_id()), name="Like", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="placeext.like",
        approval=FlowApproval.AUTOMATIC, network_id="x.network",
    ))
    await flows.run(ctx, interaction_id)
    assert liker.liked == [("post-outside", "A liked reply.")]
    await ready.migrator.execute(
        f"update conv_interactions set visibility = 'private' where id = '{interaction_id}'"
    )
    with pytest.raises(PolicyRefused):
        await flows.run(ctx, interaction_id)
    assert len(liker.liked) == 1


class _LikeSender:
    """An outside module's adapter. It records the action it is asked to send."""

    def __init__(self, floors: tuple[str, ...]) -> None:
        self._floors = floors
        self.liked: list[str] = []
        self.replied: list[str] = []

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def like(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.liked.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="liked")

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.replied.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="replied")


def test_recovery_sends_the_modules_own_action_and_never_a_reply(
    ready: SimpleNamespace, base_rules: None,
) -> None:
    """A claimed approval with no journal row recovers the run's own action.

    The review's failure shape: recovery defaulted an unknown action id to
    ``conversations.reply``, so a module's like would be sent as a public reply.
    """
    run(_recovery_sends_the_own_action(ready))


async def _recovery_sends_the_own_action(ready: SimpleNamespace) -> None:
    from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
    from kazsocial.modules.governor.ports import UseKind
    from kazsocial.modules.runtime.services.registry import AdapterRegistry

    world = await _resume_org(ready, hold=False)
    registries = _outside_action(ready.started.registries)
    store = PostgresConversationStore({"database": ready.app}, registries=registries)
    await ready.migrator.execute(
        "insert into profile_modules (id, tenant_id, module_id, enabled) values "
        f"('{new_id()}', '{_RESUME_TENANT}', 'placeext', true)"
    )
    await ready.migrator.execute(
        "insert into profile_options (id, tenant_id, option_id, enabled) values "
        f"('{new_id()}', '{_RESUME_TENANT}', 'placeext.like.option', true)"
    )
    from kazsocial.modules.profiles.services.profiles import install_rules

    await ready.migrator.execute(install_rules(registries, ready.started.modules))
    floors = tuple(
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    liker = _LikeSender(floors)
    adapters = AdapterRegistry(
        {"x.network": liker}, {},
        {"x.network": (
            ("placeext.like", "like", "in_reply_to"),
            ("conversations.reply", "reply", "in_reply_to"),
        )},
        {"x.network": "polling"},
    )
    config = {"database": ready.app}
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, liker, _Rules(), registries, ready.app, adapters,
    )
    flows = FlowService(
        PostgresFlowStore(config), store, registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        liker, _Drafting(), approvals=world.desk, adapters=adapters,
        modules=ready.started.modules,
    )
    ctx = world.ctx
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_RESUME_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-like-{uuid4().hex[:8]}", handle="like",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id="person-like", handle="like", first_seen=now, last_seen=now,
    ))
    interaction_id = InteractionId(new_id())
    external = "post-like"
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions",
        receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_id, account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=external, visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    ),))
    await ready.migrator.execute(
        "insert into tenant_settings (id, tenant_id, key, value) values "
        f"('{new_id()}', '{_RESUME_TENANT}', 'governor.public_approval', '\"required\"') "
        "on conflict (tenant_id, key) do update set value = excluded.value"
    )
    draft_id = await _draft(
        store, ctx, account_id, interaction_id, "A like.", now, action="placeext.like",
    )
    request = await governor._open_request(ctx, ProposedAction(
        action="placeext.like", account_id=account_id, interaction_id=interaction_id,
        person_id=person_id, text="A like.",
    ), draft_id, 1)
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{request}', '{world.member}', "
        "'approve', 'desk')"
    )
    decision = await governor.decide(ctx, ProposedAction(
        action="placeext.like", account_id=account_id, interaction_id=interaction_id,
        person_id=person_id, text="A like.", draft_id=draft_id, draft_version=1,
    ), UseKind.MENTION)
    assert decision.outcome is GovernorOutcome.ALLOW
    assert decision.approval_request_id == request
    await governor.permit(ctx, decision.id)
    answer_id = new_id()
    run_id = FlowRunId(new_id())
    await PostgresFlowStore(config).start_reply(ctx, FlowRun(
        id=run_id, flow_id=None, action_id="placeext.like",
        status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
        interaction_id=interaction_id, account_id=account_id, person_id=person_id,
        draft_id=draft_id, answer_id=answer_id,
    ), FlowAnswer(
        id=answer_id, account_id=account_id,
        post_key=hashlib.sha256(f"{account_id}:{external}".encode()).hexdigest(),
    ))
    await PostgresFlowStore(config).set_waiting_request(ctx, run_id, request, None)
    assert liker.liked == [] and liker.replied == []
    assert await flows._resume_completed(ctx) == 1
    assert await ready.migrator.fetch_text(
        f"select status from flow_runs where id = '{run_id}'"
    ) == "done"
    assert liker.liked == ["A like."]
    assert liker.replied == []
    assert await flows._resume_completed(ctx) == 0
    assert liker.liked == ["A like."]


def test_the_desk_links_through_the_postgres_store() -> None:
    """The desk's default link store is the production Postgres one.

    The review's gap: the guide named ``PostgresChannelLinks`` but nothing
    proved the desk used it. The session records the SQL the desk causes, so
    the insert into ``channel_links`` must come from that store.
    """
    from kazsocial.kernel.ids import MemberId
    from kazsocial.kernel.registry import Registered, Registries
    from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    class _Session:
        def __init__(self, seen: list[str]) -> None:
            self.seen = seen

        async def fetch_value(self, sql: str, args: object) -> object:
            del args
            self.seen.append(sql)
            if "channel_connections" in sql and "status" in sql:
                return "active"
            return True

        async def execute(self, sql: str, args: object) -> None:
            del args
            self.seen.append(sql)

    class _Database:
        def __init__(self) -> None:
            self.seen: list[str] = []

        async def transaction(self, ctx: object, work) -> object:
            del ctx
            return await work(_Session(self.seen))

    database = _Database()
    registries = Registries((Registered(RegistryKind.OPTIONS, "desk.channel", "desk", object()),))
    desk = ApprovalDesk(database, None, None, None, registries=registries)
    desk.connection = ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="desk.channel", name="desk",
        adapter="desk.channel",
    )
    ctx = Context(tenant_id=TenantId(new_id()), actor=Actor(ActorKind.SYSTEM, new_id()),
                  trace_id="links")
    code = run(desk.issue_code(ctx, MemberId(new_id())))
    assert code
    assert any("insert into channel_links" in sql for sql in database.seen), database.seen


@pytest.fixture
def base_rules(ready: SimpleNamespace):
    """Put the base rules back after a test installed an outside module's."""
    yield

    async def restore() -> None:
        from kazsocial.modules.profiles.services.profiles import install_rules

        await ready.migrator.execute(
            install_rules(ready.started.registries, ready.started.modules)
        )

    run(restore())


def test_a_held_option_is_turned_off_and_never_operational(
    ready: SimpleNamespace, base_rules: None,
) -> None:
    """A held option is reconciled when rules are installed, excluded when read,
    and a disagreement between the two refuses every read (and so a start).

    The review's failure: an option enabled under one rule version keeps
    answering after the next version holds it.
    """
    run(_held_option(ready))


async def _held_option(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.registry import Declaration, Registered, Registries, RegistryKind
    from kazsocial.modules.profiles.services.profiles import install_rules

    tenant, workspace = uuid4(), uuid4()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'held-{str(tenant)[:8]}', 'Held', 'موقوف', 'individual')"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')"
    )
    held = "x.held.until_terms"
    await ready.migrator.execute(
        "insert into profile_options (id, tenant_id, option_id, enabled) values "
        f"('{new_id()}', '{tenant}', '{held}', true)"
    )
    registries = Registries((
        *ready.started.registries.entries,
        Registered(RegistryKind.HELD, held, "networks.x",
                   Declaration(held, Bilingual("Held", "موقوف"))),
    ))
    await ready.migrator.execute(install_rules(registries, ready.started.modules))
    assert await ready.migrator.fetch_text(
        "select enabled::text from profile_options "
        f"where tenant_id = '{tenant}' and option_id = '{held}'"
    ) == "false"
    assert await ready.migrator.fetch_text(
        f"select kazsocial_option_enabled('{tenant}', '{held}')"
    ) == "f"
    await ready.migrator.execute(
        "do $held$ begin "
        "set local session_replication_role = replica; "
        "update profile_options set enabled = true, off_cause = null "
        f"where tenant_id = '{tenant}' and option_id = '{held}'; "
        "end $held$;"
    )
    with pytest.raises(Exception, match="held option is enabled"):
        await ready.migrator.fetch_text(
            f"select kazsocial_option_enabled('{tenant}', '{held}')"
        )
    # Leave no enabled held row behind: a later install with no tenant bound
    # would refuse because of this organisation's planted row.
    await ready.migrator.execute(
        "do $held$ begin "
        "set local session_replication_role = replica; "
        "update profile_options set enabled = false, off_cause = 'organisation' "
        f"where tenant_id = '{tenant}' and option_id = '{held}'; "
        "end $held$;"
    )


def test_a_live_delivery_is_not_reconciled_from_under_its_worker(
    ready: SimpleNamespace,
) -> None:
    """A running effect is reconciled only after its lease, and never past a completion.

    The review's failure: any pending or running effect could be reconciled at
    once, so a slow send was recorded absent and its answer slot released while
    it was still in progress. A check that waits on the worker's row lock sees
    the completion and changes nothing.
    """
    run(_live_reconcile(ready))


async def _live_reconcile(ready: SimpleNamespace) -> None:
    import psycopg

    world = await _reconcile_org(ready, "live")
    planted = await _plant_effect(
        ready, world, status="running", external=None,
        publication="pending", run="running",
    )
    early = _HeldReconcile(ready.vault._values[_APP_REF], external="too-early")
    with pytest.raises(PolicyRefused):
        await _host(world, early).settle(
            world.ctx, "x.network", world.account_a, UUID(planted.effect),
        )
    assert early.calls == []
    assert (await _effect_view(ready, world, planted))[0] == "running"

    await ready.migrator.execute(
        "update effect_journal set created_at = now() - interval '2 minutes' "
        f"where id = '{planted.effect}'"
    )
    holder = await psycopg.AsyncConnection.connect(ready.vault._values[_APP_REF])
    try:
        await holder.execute(
            "select set_config('kazsocial.tenant_id', %s, false)", (world.tenant,),
        )
        await holder.execute(
            "select id from effect_journal where id = %s for update", (planted.effect,),
        )
        late = _HeldReconcile(
            ready.vault._values[_APP_REF], outcome=Outcome.REFUSED, external="absent-late",
        )
        task = asyncio.create_task(_host(world, late).settle(
            world.ctx, "x.network", world.account_a, UUID(planted.effect),
        ))
        for _ in range(200):
            if not task.done() and late.calls:
                break
            await asyncio.sleep(0.02)
        assert late.calls and not task.done(), "the check did not wait on the worker's row"
        await holder.execute(
            "update effect_journal set status = 'done', external_id = 'landed' where id = %s",
            (planted.effect,),
        )
        await holder.commit()
        await task
    finally:
        await holder.close()
    status, external, publication, published_as, run = await _effect_view(ready, world, planted)
    assert (status, external, publication, published_as, run) == (
        "done", "landed", "pending", "", "running",
    )


def test_a_failed_preflight_does_not_release_another_workers_claim(
    ready: SimpleNamespace,
) -> None:
    """Worker A holds the claim; worker B refuses at its final gate and releases nothing.

    The review's failure: ``_deliver`` returned a refusal without claiming an
    answer, and its caller released the answer by account and post key. A had
    not stored its run yet, so B deleted A's slot and another delivery key
    could send.
    """
    run(_no_cross_release(ready))


class _RefuseWhileSending(_RacingSender):
    """Allows the first delivery's floors. Once it is in the network, refuses."""

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(
            FloorVerdict(floor, not self.in_send.is_set() or index > 0)
            for index, floor in enumerate(self._floors)
        )


async def _no_cross_release(ready: SimpleNamespace) -> None:
    world = await _delivery_world(ready, "owner")
    sender = _RefuseWhileSending(
        tuple(
            entry.id for entry in ready.started.registries.entries
            if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
        ),
        ready.vault._values[_APP_REF],
    )
    world.flows._network = sender
    first = asyncio.create_task(world.flows._send(
        world.ctx, world.interaction, world.draft, world.version, None,
        "flows.answer", "conversations.reply",
    ))
    for _ in range(500):
        if sender.in_send.is_set():
            break
        await asyncio.sleep(0.02)
    assert sender.in_send.is_set()
    _run_id, result = await world.flows._send(
        world.ctx, world.interaction, world.draft, world.version, None,
        "flows.answer", "conversations.reply",
    )
    assert result.outcome is Outcome.REFUSED
    held = await ready.migrator.fetch_text(
        "select count(*) from flow_answers "
        f"where account_id = '{world.account_id}'"
    )
    assert held == "1", "the refused preflight released the live claim"
    sender.release.set()
    await first
    assert sender.sent == [world.version.text]


def test_a_flow_that_names_a_policy_is_not_satisfied_by_another(
    ready: SimpleNamespace,
) -> None:
    """Repair 1: the policy id is part of the approval binding.

    An approved request under another policy, or under none, is not this
    flow's approval, and the opener does not hand it back either.
    """
    run(_policy_binding(ready))


async def _policy_binding(ready: SimpleNamespace) -> None:
    from kazsocial.modules.conversations.ports import ProposedAction
    from kazsocial.modules.governor.ports import Outcome

    async def propose(label: str):
        world = await _delivery_world(ready, label)
        return world, ProposedAction(
            action="conversations.reply", account_id=world.account_id,
            interaction_id=world.interaction.id, person_id=world.interaction.person_id,
            text=world.version.text, draft_id=world.draft.id,
            draft_version=world.version.number,
        )

    async def policy(account_id, priority: int):
        found = new_id()
        await ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver, account_id) "
            f"values ('{found}', '{_RACE_TENANT}', 'conversations.reply', 1, {priority}, "
            f"false, '{account_id}')"
        )
        return found

    world, proposed = await propose("policy-one")
    other = await policy(world.account_id, 0)
    named = await policy(world.account_id, 1)
    governor = world.flows._governor
    request = await governor._open_request(
        world.ctx, proposed, world.draft.id, world.version.number, named_policy=other,
    )
    member = await _reviewer(ready, _RACE_TENANT, "policy-one")
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RACE_TENANT}', '{request}', '{member}', 'approve', 'desk')"
    )
    assert await ready.migrator.fetch_text(
        f"select status from approval_requests where id = '{request}'"
    ) == "approved"
    asked = await governor.check_approval(
        world.ctx, proposed, requires_approval=True, approval_policy_id=named,
    )
    assert asked.outcome is Outcome.ASK

    world, proposed = await propose("policy-two")
    other = await policy(world.account_id, 0)
    named = await policy(world.account_id, 1)
    governor = world.flows._governor
    request = await governor._open_request(
        world.ctx, proposed, world.draft.id, world.version.number, named_policy=other,
    )
    opened = await governor._open_request(
        world.ctx, proposed, world.draft.id, world.version.number, named_policy=named,
    )
    assert opened != request
    assert await ready.migrator.fetch_text(
        f"select policy_id::text from approval_requests where id = '{opened}'"
    ) == str(named)
    assert await ready.migrator.fetch_text(
        f"select status from approval_requests where id = '{request}'"
    ) == "superseded"


def test_recovery_settles_the_effect_of_the_claimed_version(
    ready: SimpleNamespace,
) -> None:
    """Repair 4: a version written after the send must not hide its effect.

    The effect key used to be built from the latest version. Version 1 was
    sent, version 2 was written, and the run waited for ever.
    """
    run(_recovery_after_newer_version(ready))


async def _recovery_after_newer_version(ready: SimpleNamespace) -> None:
    from kazsocial.modules.conversations.ports import ProposedAction
    from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
    from kazsocial.modules.governor.ports import UseKind

    world = await _delivery_world(ready, "recover", hold=False)
    ctx = world.ctx
    governor = world.flows._governor
    store = world.flows._conversations
    proposed = ProposedAction(
        action="conversations.reply", account_id=world.account_id,
        interaction_id=world.interaction.id, person_id=world.interaction.person_id,
        text=world.version.text, draft_id=world.draft.id,
        draft_version=world.version.number,
    )
    asked = await governor.decide(ctx, proposed, UseKind.MENTION, requires_approval=True)
    assert asked.outcome is GovernorOutcome.ASK
    request = await governor._open_request(
        ctx, proposed, world.draft.id, world.version.number,
    )
    post_key = hashlib.sha256(
        f"{world.account_id}:{world.interaction.external_id}".encode(),
    ).hexdigest()
    answer = FlowAnswer(id=new_id(), account_id=world.account_id, post_key=post_key)
    waiting = FlowRun(
        id=FlowRunId(new_id()), flow_id=None, action_id="flows.answer",
        status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
        interaction_id=world.interaction.id, account_id=world.account_id,
        person_id=world.interaction.person_id, draft_id=world.draft.id,
        decision_id=asked.id, answer_id=answer.id,
    )
    await world.flows._store.start_reply(ctx, waiting, answer)
    await world.flows._store.set_waiting_request(ctx, waiting.id, request, None)
    member = await _reviewer(ready, _RACE_TENANT, "recover")
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RACE_TENANT}', '{request}', '{member}', 'approve', 'desk')"
    )
    allowed = await governor.decide(ctx, proposed, UseKind.MENTION, requires_approval=True)
    assert allowed.outcome is GovernorOutcome.ALLOW
    assert allowed.approval_request_id == request
    assert await governor._claim_approval(ctx, allowed)
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, summary) values "
        f"('{new_id()}', '{_RACE_TENANT}', 'conversations.reply', '{world.account_id}', "
        f"'conversations.reply:{world.interaction.id}:1', 'digest', 'done', 'sent')"
    )
    await store.add_version(ctx, DraftVersion(
        id=new_id(), draft_id=world.draft.id, number=2, text="Second wording.",
        language="en", written_at=datetime.now(timezone.utc), by_agent=True,
    ))
    handled = await world.flows._recover_approved(
        ctx, world.interaction.id, {"draft_id": str(world.draft.id)}, request,
    )
    assert handled is True
    assert await ready.migrator.fetch_text(
        f"select status from flow_runs where id = '{waiting.id}'"
    ) == "done"
    assert world.sender.sent == []


def test_a_completion_without_a_waiting_run_stays_pending(
    ready: SimpleNamespace,
) -> None:
    """Repair 2: an early approval is retried, not silently consumed.

    Two connections: one holds the lease, the other skips it. After the lease
    is released the event is tried again, stays pending while no run exists,
    and is recorded as failed after the last bounded attempt.
    """
    run(_completion_kept(ready))


async def _completion_kept(ready: SimpleNamespace) -> None:
    import psycopg

    tenant = new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{tenant}', 'early-{str(tenant)[:8]}', 'Early', 'مبكر')"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(str(tenant))), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="early",
    )
    flows = FlowService(PostgresFlowStore({"database": ready.app}))
    event, request = new_id(), new_id()
    payload = (
        '{"status": "approved", "subject_id": "%s", "draft_id": "%s", "draft_version": 1}'
        % (new_id(), new_id())
    )
    await ready.migrator.execute(
        "insert into domain_events (id, tenant_id, event_type, "
        "aggregate_type, aggregate_id, actor_kind, payload) values "
        f"('{event}', '{tenant}', 'approvals.decided', "
        f"'approval_request', '{request}', 'system', '{payload}')"
    )

    def state() -> str:
        return (
            f"select status || ':' || attempts from domain_events where id = '{event}'"
        )

    holder = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=False,
    )
    try:
        await holder.execute("select set_config('kazsocial.tenant_id', %s, true)", (str(tenant),))
        found = (await (await holder.execute(
            "select id from kazsocial_lease_approval_completion(%s)", (tenant,),
        )).fetchone())[0]
        assert str(found) == str(event)
        await flows._resume_completed(ctx)
        assert await ready.migrator.fetch_text(state()) == "pending:0"
    finally:
        await holder.rollback()
        await holder.close()

    await flows._resume_completed(ctx)
    assert await ready.migrator.fetch_text(state()) == "pending:1"
    assert await ready.migrator.fetch_text(
        f"select dispatched_at is null from domain_events where id = '{event}'"
    ) == "t"

    await ready.migrator.execute(
        f"update domain_events set attempts = 9, next_attempt_at = null where id = '{event}'"
    )
    await flows._resume_completed(ctx)
    assert await ready.migrator.fetch_text(
        f"select status || ':' || last_error_code from domain_events where id = '{event}'"
    ) == "failed:no waiting run for the approval"


class _FailingSender(_RacingSender):
    """The first send raises the failure; every send is counted."""

    def __init__(self, floors, failure) -> None:
        super().__init__(floors, "", hold=False)
        self.failure = failure
        self.calls = 0

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to, content
        self.calls += 1
        raise self.failure

    async def send_private(self, ctx, permit, account_id, person, content):
        del ctx, permit, account_id, person, content
        self.calls += 1
        raise self.failure


_TRANSPORT_FAILURES = (
    ("not_started", "DeliveryNotStarted", Outcome.REFUSED, "refused"),
    ("timeout_after_send", "DeliveryUnknown", Outcome.UNKNOWN, "unknown"),
    ("broken_response", "DeliveryUnknown", Outcome.UNKNOWN, "unknown"),
    ("oversized_response", "DeliveryUnknown", Outcome.UNKNOWN, "unknown"),
    ("unexpected", "RuntimeError", Outcome.UNKNOWN, "unknown"),
)


@pytest.mark.parametrize("name,error,outcome,stored", _TRANSPORT_FAILURES)
def test_a_transport_failure_records_an_honest_outcome(
    ready: SimpleNamespace, name: str, error: str, outcome: Outcome, stored: str,
) -> None:
    """The whole route: a failure before sending is a refusal, anything after is unknown.

    The journal keeps the stored outcome, the slot follows it (released only
    for a refusal), and a second attempt does not call the network again.
    """
    run(_transport_cell(ready, name, error, outcome, stored))


async def _transport_cell(
    ready: SimpleNamespace, name: str, error: str, outcome: Outcome, stored: str,
) -> None:
    from kazsocial.kernel import errors

    failure = (
        errors.DeliveryNotStarted("The request was not sent. الطلب لم يُرسل.")
        if error == "DeliveryNotStarted"
        else errors.DeliveryUnknown("The outcome is unknown. النتيجة غير معروفة.")
        if error == "DeliveryUnknown"
        else RuntimeError("unexpected")
    )
    world = await _delivery_world(ready, f"tx-{name}", hold=False)
    floors = tuple(
        entry.id for entry in ready.started.registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    sender = _FailingSender(floors, failure)
    world.flows._network = sender
    _run_id, result = await world.flows._send(
        world.ctx, world.interaction, world.draft, world.version, None,
        "flows.answer", "conversations.reply",
    )
    assert result.outcome is outcome
    assert await ready.migrator.fetch_text(
        "select status from effect_journal "
        f"where target = '{world.account_id}' order by created_at desc limit 1"
    ) == stored
    slot = await ready.migrator.fetch_text(
        f"select count(*) from flow_answers where account_id = '{world.account_id}'"
    )
    assert slot == ("0" if outcome is Outcome.REFUSED else "1")
    calls = sender.calls
    _run_id, again = await world.flows._send(
        world.ctx, world.interaction, world.draft, world.version, None,
        "flows.answer", "conversations.reply",
    )
    assert sender.calls == calls, "a second attempt sent again"
    assert again.outcome is not Outcome.DONE


# ---- the send worker: policy, durable cards, stuck runs, race 11 ------------

_CARD_WORK_LOCK = 14001421


class _RecordingChannel:
    """A staff channel that records every card it sends."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.failures: list[BaseException] = []
        self.holding: tuple[asyncio.Event, asyncio.Event] | None = None
        self.down = False
        self.attempts = 0

    async def send_card(self, ctx, connection, chat_id, card):
        from kazsocial.modules.channels.ports import SentMessage

        del ctx, connection
        self.attempts += 1
        if self.down:
            from kazsocial.kernel.errors import DeliveryNotStarted

            raise DeliveryNotStarted("The chat app is down.")
        if self.failures:
            raise self.failures.pop(0)
        if self.holding is not None:
            entered, release = self.holding
            entered.set()
            await release.wait()
        self.sent.append((str(chat_id), card.body))
        return SentMessage(external_id=f"card-{len(self.sent)}", chat_id=chat_id)


async def _linked_reviewer(ready: SimpleNamespace, world, name: str, tag: str = "") -> None:
    """A member who may decide, with a verified link to the desk connection."""
    label = f"{name}-{tag}" if tag else name
    member = await _member(ready, _RESUME_TENANT, label)
    role, link = new_id(), new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_RESUME_TENANT}', 'reviewer-{label}', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{member}', '{role}', 'tenant')"
    )
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link}', '{_RESUME_TENANT}', '{member}', '{world.connection}', "
        f"'{label}', 'chat-{name}', now())"
    )


async def _card_world(ready: SimpleNamespace, *, reviewers: int = 1, tag: str = ""):
    world = await _resume_org(ready, hold=False)
    channel = _RecordingChannel()
    world.desk._channel = channel
    world.channel = channel
    await _resume_link(ready, world)
    for number in range(1, reviewers):
        await _linked_reviewer(ready, world, f"reviewer-{number}", tag)
    return world


class _PressCards:
    """A staff channel for one connection: records cards, presses one on demand."""

    def __init__(self, vault, chat: str, sender: str, secret: str) -> None:
        self.config = {"secrets": vault}
        self.chat = chat
        self.sender = sender
        self.secret = secret
        self.payload = ""
        self.cards: list[tuple[str, str]] = []

    async def verify_webhook(self, headers, body, secret):
        del headers, body
        return bool(secret) and secret == self.secret

    async def parse_webhook(self, headers, body):
        from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind

        del headers, body
        return (IncomingMessage(
            kind=MessageKind.BUTTON_PRESS, chat_id=self.chat, chat_type=ChatType.DIRECT,
            sender_id=self.sender, external_id=f"press-{self.sender}",
            received_at=datetime.now(timezone.utc), button_payload=self.payload,
        ),)

    async def send_card(self, ctx, connection, chat_id, card):
        from kazsocial.modules.channels.ports import SentMessage

        del ctx, connection
        self.cards.append((str(chat_id), card.body))
        return SentMessage(external_id=f"card-{len(self.cards)}", chat_id=chat_id)


class _Channels:
    """The adapters of the made-up connections, by kind."""

    def __init__(self, by_kind) -> None:
        self._by_kind = by_kind

    def channel(self, channel_id: str):
        return self._by_kind[channel_id]


async def _second_channel(ready, kind: str, name: str):
    """A second active general connection, with its webhook secret."""
    hook, connection = new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_RESUME_TENANT}', '{name}-hook-{hook}', 'channel')"
    )
    await ready.migrator.execute(
        "insert into channel_connections "
        "(id, tenant_id, kind, name, signing_secret_ref_id, status) values "
        f"('{connection}', '{_RESUME_TENANT}', '{kind}', '{name}', '{hook}', 'active')"
    )
    ready.vault._values[f"secret://{hook}"] = f"{name}-secret"
    return connection, f"{name}-secret"


async def _link_member(ready, member, connection, user: str, chat: str):
    link = new_id()
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link}', '{_RESUME_TENANT}', '{member}', '{connection}', "
        f"'{user}', '{chat}', now())"
    )


def test_a_request_asks_every_connection_once(ready: SimpleNamespace) -> None:
    """K6: two general chat connections. Each reviewer is asked once, on their own.

    The review's failure: the directory returned the first general connection,
    so a reviewer linked on the second chat app was never asked. A request
    belongs to the organisation, not to one desk. A decision from either
    connection releases the waiting reply.
    """
    run(_every_connection(ready))


async def _every_connection(ready: SimpleNamespace) -> None:
    from kazsocial.composition import DeskDirectory

    world = await _card_world(ready)
    teams, teams_secret = await _second_channel(ready, "channel.teams", "teams")
    second = await _reviewer(ready, _RESUME_TENANT, "second")
    await _link_member(ready, second, teams, "teams-user", "chat-teams")
    telegram = _PressCards(ready.vault, "chat-resume", "staff-resume", "hook-secret")
    teams_app = _PressCards(ready.vault, "chat-teams", "teams-user", teams_secret)
    directory = DeskDirectory(
        ready.app, world.store,
        _Channels({"channel.telegram": telegram, "channel.teams": teams_app}),
        world.governor._open_request, world.governor._mark_executed,
        registries=ready.started.registries, effects=world.flows._effects,
    )
    world.flows._approvals = directory

    async def card_case(label: str, text: str):
        case = await _waiting_card_run(ready, world, label, text)
        interaction = await world.store.get_interaction(world.ctx, case.interaction)
        draft = await world.store.get_draft(world.ctx, case.draft)
        version = (await world.store.versions(world.ctx, case.draft))[-1]
        await directory.send_card(world.ctx, interaction, case.request, draft, version)
        return case

    async def card_of(case, member):
        return str(await ready.migrator.fetch_text(
            "select id::text from channel_approval_cards "
            f"where approval_request_id = '{case.request}' and member_id = '{member}'"
        ))

    first = await card_case("every-1", "The first wording.")
    assert telegram.cards == [("chat-resume", "The first wording.")]
    assert teams_app.cards == [("chat-teams", "The first wording.")]

    # The same request again: the journal key is the request and the link.
    interaction = await world.store.get_interaction(world.ctx, first.interaction)
    draft = await world.store.get_draft(world.ctx, first.draft)
    version = (await world.store.versions(world.ctx, first.draft))[-1]
    await directory.send_card(world.ctx, interaction, first.request, draft, version)
    assert len(telegram.cards) == 1 and len(teams_app.cards) == 1

    teams_app.payload = f"approve:{await card_of(first, second)}"
    await directory.desks[str(teams)].receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["The first wording."]

    second_case = await card_case("every-2", "The second wording.")
    telegram.payload = f"approve:{await card_of(second_case, world.member)}"
    await directory.desks[str(world.connection)].receive(world.ctx, {}, b"{}")
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["The first wording.", "The second wording."]


_K5 = re.compile(r"```python runtime\n(.*?)```", re.DOTALL)


def test_the_composition_example_in_both_guides_runs(ready: SimpleNamespace) -> None:
    """K5: the runtime example printed in each guide runs as printed.

    From an empty database and the installed modules, the example creates the
    account, the interaction and the draft, then reaches one approved, sent
    reply: the governor asks, the reviewer presses, the worker sends.
    """
    run(_both_guides_example(ready))


async def _both_guides_example(ready: SimpleNamespace) -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    blocks = [
        _K5.findall((root / "docs" / name).read_text(encoding="utf-8"))
        for name in ("10-developer-guide.md", "10-developer-guide.ar.md")
    ]
    assert all(len(found) == 1 for found in blocks), "each guide prints one runtime example"
    assert blocks[0] == blocks[1], "the two guides print different code"
    for guide in blocks:
        for block in guide:
            world = await _guide_world(ready)
            namespace: dict = {}
            exec(block, namespace)
            await namespace["demo"](
                database=world.database, registries=ready.started.registries,
                modules=ready.started.modules, secrets=ready.vault, models=object(),
                registry=world.registry, ctx=world.world.ctx, account=world.account,
                cursor=world.cursor, interaction=world.interaction, draft=world.draft,
                version=world.version, press=world.press,
            )
            assert world.world.sender.sent == ["The guide wording."]


class _GuideRegistry:
    """The adapters the example's runtime reaches: one channel, one simulator network."""

    def __init__(self, channel, sender) -> None:
        self._channel = channel
        self._sender = sender

    def channel(self, adapter):
        del adapter
        return self._channel

    def network(self, network_id):
        del network_id
        return self._sender

    def binding(self, network_id, action):
        del network_id
        if action == "conversations.reply":
            return "reply", "in_reply_to"
        raise PolicyRefused(
            "This network does not declare that action.", policy_id="runtime.dispatch",
        )

    def intake(self, network_id):
        del network_id
        return "polling"

    def streaming_channels(self):
        return ()


class _OnlyTenant:
    """The pool as it is, with the worker discovering one organisation."""

    def __init__(self, inner, tenant: str) -> None:
        self._inner = inner
        self._tenant = tenant

    async def tenant_ids(self):
        return [TenantId(UUID(self._tenant))]

    def __getattr__(self, name):
        return getattr(self._inner, name)


async def _guide_world(ready: SimpleNamespace):
    world = await _card_world(ready)
    channel = _PressCards(ready.vault, "chat-resume", "staff-resume", "hook-secret")
    world.desk._channel = channel
    world.channel = channel
    now = datetime.now(timezone.utc)
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_RESUME_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-guide-{uuid4().hex[:8]}", handle="guide",
        status=AccountStatus.CONNECTED, connected_at=now,
    )
    cursor = IntakeCursor(
        id=new_id(), account_id=account.id, stream="mentions",
        receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
    )
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account.id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id="post-guide", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, text="hello", language="en",
    )
    draft = Draft(
        id=DraftId(new_id()), account_id=account.id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
    )
    version = DraftVersion(
        id=new_id(), draft_id=draft.id, number=1, text="The guide wording.",
        language="en", written_at=now, by_agent=True,
    )

    async def press(draft_id):
        card = await ready.migrator.fetch_text(
            "select id::text from channel_approval_cards "
            f"where draft_id = '{draft_id}' and member_id = '{world.member}'"
        )
        channel.payload = f"approve:{card}"
        await world.desk.receive(world.ctx, {}, b"{}")

    return SimpleNamespace(
        world=world, database=_OnlyTenant(ready.app, _RESUME_TENANT),
        registry=_GuideRegistry(channel, world.sender), account=account, cursor=cursor,
        interaction=interaction, draft=draft, version=version, press=press,
    )


async def _card_facts(ready: SimpleNamespace, world, label: str, text: str):
    """A connected account, its person, one stored interaction and a draft."""
    now = datetime.now(timezone.utc)
    account_id = await world.store.save_account(world.ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(_RESUME_WORKSPACE)),
        network=NetworkId("x.network"), external_id=f"acct-card-{label}-{uuid4().hex[:8]}", handle=label,
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    person_id = await world.store.upsert_person(world.ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"person-card-{label}", handle=label, first_seen=now, last_seen=now,
    ))
    interaction_id = InteractionId(new_id())
    external = f"post-card-{label}"
    await world.store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor="1", last_polled_at=now,
    ), (Interaction(
        id=interaction_id, account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=external, visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
    ),))
    draft_id = await _draft(world.store, world.ctx, account_id, interaction_id, text, now)
    return SimpleNamespace(
        account=account_id, person=person_id, interaction=interaction_id, draft=draft_id,
        text=text,
    )


async def _waiting_card_run(
    ready: SimpleNamespace, world, label: str, text: str, *, request: bool = True,
    named: bool = True, cards_sent: bool = False, policy=None,
):
    """A waiting run with a real request, as the send path stores it."""
    case = await _card_facts(ready, world, label, text)
    account_id, person_id, interaction_id, draft_id = (
        case.account, case.person, case.interaction, case.draft,
    )
    request_id = None
    if request:
        request_id = await world.governor._open_request(world.ctx, ProposedAction(
            action="conversations.reply", account_id=account_id, interaction_id=interaction_id,
            person_id=person_id, text=text,
        ), draft_id, 1, named_policy=policy)
    answer_id = new_id()
    run_id = FlowRunId(new_id())
    await PostgresFlowStore({"database": ready.app}).start_reply(world.ctx, FlowRun(
        id=run_id, flow_id=None, action_id="flows.answer",
        status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
        interaction_id=interaction_id, account_id=account_id, person_id=person_id,
        draft_id=draft_id, answer_id=answer_id,
    ), FlowAnswer(
        id=answer_id, account_id=account_id,
        post_key=hashlib.sha256(
            f"{account_id}:post-card-{label}".encode(),
        ).hexdigest(),
    ))
    store = PostgresFlowStore({"database": ready.app})
    if request_id is not None and named:
        await store.set_waiting_request(world.ctx, run_id, request_id, policy)
    if cards_sent:
        await store.mark_cards_sent(world.ctx, run_id)
    return SimpleNamespace(
        account=account_id, person=person_id, interaction=interaction_id, draft=draft_id,
        request=request_id, run=run_id, text=text,
    )


async def _card_record(world, case):
    interaction = await world.store.get_interaction(world.ctx, case.interaction)
    draft = await world.store.get_draft(world.ctx, case.draft)
    version = (await world.store.versions(world.ctx, case.draft))[-1]
    return await world.flows._record(
        world.ctx, interaction, draft, version, None, draft.action,
        flow_action="flows.answer",
    )


def test_a_waiting_send_uses_the_policy_of_its_own_request(ready: SimpleNamespace) -> None:
    """An approved request under another policy must not release the run.

    The waiting run's record used to be built with no flow, so the policy was
    lost and the approval step accepted any approved request for the binding.
    The run's own request is the only one claimed.
    """
    run(_policy_at_send_time(ready))


async def _policy_at_send_time(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "policy-send", "Policy wording.", cards_sent=True,
    )
    named, other = new_id(), new_id()
    for policy, priority in ((other, 0), (named, 1)):
        await ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver, account_id) "
            f"values ('{policy}', '{_RESUME_TENANT}', 'conversations.reply', 1, {priority}, "
            f"false, '{case.account}')"
        )
    member = await _reviewer(ready, _RESUME_TENANT, "policy-send")
    older = await world.governor._open_request(world.ctx, ProposedAction(
        action="conversations.reply", account_id=case.account,
        interaction_id=case.interaction, person_id=case.person, text=case.text,
    ), case.draft, 1, named_policy=other)
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{older}', '{member}', 'approve', 'desk')"
    )
    mine = await world.governor._open_request(world.ctx, ProposedAction(
        action="conversations.reply", account_id=case.account,
        interaction_id=case.interaction, person_id=case.person, text=case.text,
    ), case.draft, 1, named_policy=named)
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{mine}', '{member}', 'approve', 'desk')"
    )
    flow_id = FlowId(new_id())
    await world.flows._store.create_flow(world.ctx, Flow(
        id=flow_id, name="policy-send", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.POLICY, approval_policy_id=named,
    ))
    await ready.migrator.execute(
        f"update flow_runs set approval_request_id = '{mine}', approval_policy_id = '{named}', "
        f"flow_id = '{flow_id}' where id = '{case.run}'"
    )
    await world.flows._publish_approved(world.ctx, case.interaction)
    assert world.sender.sent == [case.text]
    assert await ready.migrator.fetch_text(
        f"select executed_at is not null from approval_requests where id = '{mine}'"
    ) == "t"
    assert await ready.migrator.fetch_text(
        f"select executed_at is null from approval_requests where id = '{older}'"
    ) == "t"


def test_the_worker_finishes_cards_a_crash_left_unsent(ready: SimpleNamespace) -> None:
    """After a crash at any of the three steps, a normal Host pass asks each reviewer once.

    The waiting run is the durable record: the request is reopened under its
    key and the cards under the request-and-link key. A card already sent is
    not sent again.
    """
    run(_cards_after_crash(ready))


async def _first(items):
    return items[:1]


async def _cards_after_crash(ready: SimpleNamespace) -> None:
    for state in ("after_open", "after_run", "between_cards"):
        world = await _card_world(ready, reviewers=2, tag=state)
        case = await _waiting_card_run(
            ready, world, f"crash-{state}", "Crash wording.",
            request=state != "after_run", named=state != "after_open",
        )
        if state == "between_cards":
            links = world.desk._links
            all_links = await links(world.ctx)
            world.desk._links = lambda ctx: _first(all_links)
            mark = world.flows._store.mark_cards_sent

            async def broken_mark(ctx, run_id, *, note="", _mark=mark):
                raise RuntimeError("the worker died after the first card")

            world.flows._store.mark_cards_sent = broken_mark
            try:
                await world.flows._resend_cards(
                    world.ctx, await _card_record(world, case), SimpleNamespace(
                        id=case.run, draft_id=case.draft, flow_id=None,
                        interaction_id=case.interaction, person_id=case.person,
                        status=FlowRunStatus.WAITING_FOR_APPROVAL,
                    ),
                    SimpleNamespace(request_id=case.request, policy_id=None, cards_sent_at=None),
                )
            except RuntimeError:
                pass
            finally:
                world.desk._links = links
                world.flows._store.mark_cards_sent = mark
            assert len(world.channel.sent) == 1
        await world.host.poll(world.ctx, case.account)
        await _work(world.ctx, world.host, world.flows)
        chats = [chat for chat, _body in world.channel.sent]
        assert sorted(chats) == sorted({"chat-resume", "chat-reviewer-1"}), (state, chats)
        await world.host.poll(world.ctx, case.account)
        await _work(world.ctx, world.host, world.flows)
        assert len(world.channel.sent) == 2, state


def test_a_named_policy_survives_a_crash_at_each_card_step(ready: SimpleNamespace) -> None:
    """The flow's policy is stored with its run, so a crash before the request is named is not stale.

    A flow that names a policy must not be refused as stale after a crash between
    storing the waiting run and naming its request: the run already carries the
    policy. In each case the run still waits and the drain sends its card once.
    """
    run(_named_policy_after_crash(ready))


async def _named_policy_after_crash(ready: SimpleNamespace) -> None:
    from kazsocial.modules.governor.ports import Outcome as GovernorOutcome

    for point in ("open", "run", "mark"):
        world = await _card_world(ready, tag=f"named-{point}")
        case = await _card_facts(ready, world, f"named-{point}", "Named wording.")
        named = new_id()
        await ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver, account_id) "
            f"values ('{named}', '{_RESUME_TENANT}', 'conversations.reply', 1, 5, false, "
            f"'{case.account}')"
        )
        flow_id = FlowId(new_id())
        await world.flows._store.create_flow(world.ctx, Flow(
            id=flow_id, name=f"named-{point}", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id="flows.answer",
            approval=FlowApproval.POLICY, approval_policy_id=named,
        ))
        interaction = await world.store.get_interaction(world.ctx, case.interaction)
        draft = await world.store.get_draft(world.ctx, case.draft)
        version = (await world.store.versions(world.ctx, case.draft))[-1]
        flow = await world.flows._store.get_flow(world.ctx, flow_id)
        record = await world.flows._record(
            world.ctx, interaction, draft, version, flow, draft.action,
            flow_action="flows.answer",
        )
        decision = await world.governor.decide(
            world.ctx, record.proposed(), record.semantics.use,
            requires_approval=True, approval_policy_id=named,
        )
        assert decision.outcome is GovernorOutcome.ASK, point
        owner, name, original = {
            "open": (world.flows._store, "set_waiting_request",
                     world.flows._store.set_waiting_request),
            "run": (world.desk, "open_request", world.desk.open_request),
            "mark": (world.flows._store, "mark_cards_sent", world.flows._store.mark_cards_sent),
        }[point]

        async def broken(*args, **kwargs):
            raise RuntimeError("the worker died")

        setattr(owner, name, broken)
        try:
            with pytest.raises(RuntimeError):
                await world.flows._wait(world.ctx, record, decision)
        finally:
            setattr(owner, name, original)
        await world.flows._resume_completed(world.ctx)
        assert len(world.channel.sent) == 1, point
        runs = await world.flows._store.runs_for_interaction(world.ctx, case.interaction)
        waiting = [item for item in runs if item.status is FlowRunStatus.WAITING_FOR_APPROVAL]
        assert len(waiting) == 1, point
        assert (await world.flows._waiting(world.ctx, waiting[0])).cards_sent_at is not None, point


def test_a_named_policy_adopts_only_its_own_request(ready: SimpleNamespace) -> None:
    """A flow that names a policy never adopts a request with none (or another).

    Adopting it asks staff to approve a request the governor will never accept
    for this flow. The named policy matches only itself; anything else is
    replaced by a request under the named policy.
    """
    run(_named_policy_adopts_only_itself(ready))


async def _named_policy_adopts_only_itself(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "adopt-policy", "Adopt wording.", request=False,
    )
    named = new_id()
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver, account_id) "
        f"values ('{named}', '{_RESUME_TENANT}', 'conversations.reply', 1, 5, false, "
        f"'{case.account}')"
    )
    other = await world.governor._open_request(world.ctx, ProposedAction(
        action="conversations.reply", account_id=case.account,
        interaction_id=case.interaction, person_id=case.person, text=case.text,
    ), case.draft, 1)
    await ready.migrator.execute(
        f"update approval_requests set policy_id = null where id = '{other}'"
    )
    flow_id = FlowId(new_id())
    await world.flows._store.create_flow(world.ctx, Flow(
        id=flow_id, name="adopt-policy", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.POLICY, approval_policy_id=named,
    ))
    interaction = await world.store.get_interaction(world.ctx, case.interaction)
    draft = await world.store.get_draft(world.ctx, case.draft)
    version = (await world.store.versions(world.ctx, case.draft))[-1]
    flow = await world.flows._store.get_flow(world.ctx, flow_id)
    record = await world.flows._record(
        world.ctx, interaction, draft, version, flow, draft.action, flow_action="flows.answer",
    )
    waiting = (await world.flows._store.runs_for_interaction(
        world.ctx, case.interaction,
    ))[0]
    await world.flows._adopt_request(
        world.ctx, record, waiting, await world.flows._waiting(world.ctx, waiting),
    )
    state = await world.flows._waiting(world.ctx, waiting)
    assert str(state.request_id) != str(other)
    assert str(state.policy_id) == str(named)


async def _card_effect_row(ready, account, request, link, status: str) -> None:
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, summary) values "
        f"('{new_id()}', '{_RESUME_TENANT}', 'channel.card', '{account}', "
        f"'channel.card:{request}:{link}', 'digest', '{status}', 'a card')"
    )


def test_a_refused_card_is_not_marked_sent_and_is_retried_under_its_key(
    ready: SimpleNamespace,
) -> None:
    """A card the journal refused did not go out: the run stays in the drain.

    Marking it sent would hide the reviewer for ever. The retry uses the same
    request-and-link key, so a card that did go out is never sent twice.
    """
    run(_refused_card_retried(ready))


async def _refused_card_retried(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import DeliveryNotStarted

    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "refused-card", "Refused card wording.", cards_sent=False,
    )
    world.channel.failures.append(DeliveryNotStarted("The connection was refused."))
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert world.channel.sent == []
    stored = await ready.migrator.fetch_text(
        "select status || ':' || coalesce(finished_at::text, '') from effect_journal "
        f"where target = '{case.account}'"
    )
    assert stored == "refused:", stored
    assert await _run_state(ready, case.run) == "waiting_for_approval"
    assert (await world.flows._waiting(
        world.ctx, SimpleNamespace(id=case.run),
    )).cards_sent_at is None
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert [body for _chat, body in world.channel.sent] == ["Refused card wording."]
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert len(world.channel.sent) == 1


def test_two_workers_retry_one_refused_card_once(ready: SimpleNamespace) -> None:
    """Two workers on one refused card: the reclaim is atomic, so one sends.

    The review's failure: a refused card is never sent again, or two workers
    both send it. The first worker holds the send open while the second tries.
    """
    run(_two_workers_retry_once(ready))


async def _two_workers_retry_once(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import DeliveryNotStarted

    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "two-workers", "One card.", cards_sent=False,
    )
    world.channel.failures.append(DeliveryNotStarted("The connection was refused."))
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    entered, release = asyncio.Event(), asyncio.Event()
    world.channel.holding = (entered, release)
    first = asyncio.create_task(
        world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    )
    try:
        await asyncio.wait_for(entered.wait(), timeout=10)
    except TimeoutError:
        pass
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    release.set()
    await first
    assert [body for _chat, body in world.channel.sent] == ["One card."]


def test_an_unknown_card_is_marked_sent_reported_and_not_resent(
    ready: SimpleNamespace, caplog,
) -> None:
    """An unknown card may have gone out: never resend it, and say so."""
    run(_unknown_card_reported(ready, caplog))


async def _unknown_card_reported(ready: SimpleNamespace, caplog) -> None:
    import logging

    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "unknown-card", "Unknown card wording.", cards_sent=False,
    )
    link = await _resume_link(ready, world)
    await _card_effect_row(ready, case.account, case.request, link, "unknown")
    with caplog.at_level(logging.WARNING, logger="kazsocial.modules.flows.services.loop"):
        await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert world.channel.sent == []
    assert (await world.flows._waiting(world.ctx, SimpleNamespace(id=case.run))).cards_sent_at is not None
    reported = [record.getMessage() for record in caplog.records]
    assert any(str(link) in message for message in reported), reported
    assert all("Unknown card wording." not in message for message in reported)


def test_a_reviewer_linked_later_is_asked_for_the_waiting_request(
    ready: SimpleNamespace,
) -> None:
    """A link verified after the cards went out asks the new eligible reviewer."""
    run(_late_reviewer_asked(ready))


async def _late_reviewer_asked(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "late-reviewer", "Late reviewer wording.", cards_sent=False,
    )
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    late = await _link_later(ready, world, "late")
    assert await _cards_for(ready, case.request, late) == "0"
    assert (await world.flows._waiting(
        world.ctx, SimpleNamespace(id=case.run),
    )).cards_sent_at is None
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert await _cards_for(ready, case.request, late) == "1"
    assert await _cards_for(ready, case.request, await _resume_link(ready, world)) == "1"


async def _link_later(ready: SimpleNamespace, world, name: str) -> None:
    from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind

    member = await _member(ready, _RESUME_TENANT, f"late-{name}")
    role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_RESUME_TENANT}', 'late-{name}', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{member}', '{role}', 'tenant')"
    )
    code = await world.desk.issue_code(world.ctx, member)
    await world.desk._link(world.ctx, world.desk.connection, IncomingMessage(
        kind=MessageKind.TEXT, chat_id=f"chat-late-{name}", chat_type=ChatType.DIRECT,
        sender_id=f"late-{name}", external_id=f"late-{name}",
        received_at=datetime.now(timezone.utc), text=f"/link {code}",
    ))
    found = await ready.migrator.fetch_text(
        "select id::text from channel_links "
        f"where connection_id = '{world.connection}' and external_user_id = 'late-{name}'"
    )
    return UUID(found)


async def _waiting_run(world, run_id):
    return await world.flows._store.get_run(world.ctx, run_id)


async def _cards_for(ready, request, link) -> str:
    return str(await ready.migrator.fetch_text(
        "select count(*)::text from effect_journal "
        f"where idempotency_key = 'channel.card:{request}:{link}'"
    ))


def test_a_passing_card_fault_is_retried_and_a_lasting_one_waits(
    ready: SimpleNamespace, caplog,
) -> None:
    """A fault is stored with a next attempt, not slept on, and never ends the run."""
    run(_card_faults(ready, caplog))


async def _card_faults(ready: SimpleNamespace, caplog) -> None:
    import logging
    from datetime import timedelta

    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.flows.services import loop as flow_loop

    clock = [datetime.now(timezone.utc)]
    original = flow_loop._now
    flow_loop._now = lambda: clock[0]
    try:
        world = await _card_world(ready, tag="passing")
        case = await _waiting_card_run(
            ready, world, "passing-fault", "Passing fault wording.", cards_sent=False,
        )
        read = world.store.get_draft
        calls = {"n": 0}

        async def failing_once(ctx, draft_id):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ConfigError("the database blinked")
            return await read(ctx, draft_id)

        world.store.get_draft = failing_once
        try:
            await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
        finally:
            world.store.get_draft = read
        assert world.channel.sent == []
        assert (await world.flows._waiting(
            world.ctx, SimpleNamespace(id=case.run),
        )).card_attempts == 1
        clock[0] += timedelta(seconds=2)
        await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
        assert len(world.channel.sent) == 1

        world = await _card_world(ready, tag="lasting")
        case = await _waiting_card_run(
            ready, world, "lasting-fault", "Lasting fault wording.", cards_sent=False,
        )

        async def always(ctx, draft_id):
            raise ConfigError("the database is down")

        world.store.get_draft = always
        with caplog.at_level(logging.WARNING, logger="kazsocial.modules.flows.services.loop"):
            for _ in range(5):
                await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
                clock[0] += timedelta(hours=2)
        world.store.get_draft = read
        assert await _run_state(ready, case.run) == "waiting_for_approval"
        assert (await world.flows._waiting(
            world.ctx, SimpleNamespace(id=case.run),
        )).card_attempts == 5
        reported = [record.getMessage() for record in caplog.records]
        assert any("ConfigError" in message for message in reported), reported
        assert all("Lasting fault wording." not in message for message in reported)
        await ready.migrator.execute(
            f"update approval_requests set status = 'rejected' where id = '{case.request}'"
        )
        await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
        assert await _run_state(ready, case.run) == "refused"
    finally:
        flow_loop._now = original


def test_a_short_outage_does_not_end_waiting_approvals(ready: SimpleNamespace) -> None:
    """Ten minutes of a dead chat app, then up: every waiting approval is asked once."""
    run(_short_outage(ready))


async def _short_outage(ready: SimpleNamespace) -> None:
    from datetime import timedelta

    from kazsocial.modules.flows.services import loop as flow_loop

    clock = [datetime.now(timezone.utc)]
    original = flow_loop._now
    flow_loop._now = lambda: clock[0]
    try:
        world = await _card_world(ready)
        cases = [
            await _waiting_card_run(
                ready, world, f"outage-{index}", f"Outage {index}.", cards_sent=False,
            )
            for index in range(3)
        ]
        world.channel.down = True
        end = clock[0] + timedelta(minutes=10)
        while clock[0] < end:
            await world.flows._drain_cards(world.ctx)
            clock[0] += timedelta(seconds=30)
        for case in cases:
            assert await _run_state(ready, case.run) == "waiting_for_approval"
        world.channel.down = False
        clock[0] += timedelta(hours=2)
        await world.flows._drain_cards(world.ctx)
        assert sorted(body for _chat, body in world.channel.sent) == [
            "Outage 0.", "Outage 1.", "Outage 2.",
        ]
        await world.flows._drain_cards(world.ctx)
        assert len(world.channel.sent) == 3
    finally:
        flow_loop._now = original


def test_a_granted_reviewer_role_asks_the_waiting_request(ready: SimpleNamespace) -> None:
    """C3: a grant that confers approval.decide raises the same event as a new link."""
    run(_granted_reviewer_asked(ready))


async def _linked_without_decide(ready: SimpleNamespace, world, name: str):
    member = await _member(ready, _RESUME_TENANT, name)
    link = new_id()
    await ready.migrator.execute(
        "insert into channel_links (id, tenant_id, member_id, connection_id, "
        "external_user_id, external_chat_id, verified_at) values "
        f"('{link}', '{_RESUME_TENANT}', '{member}', '{world.connection}', "
        f"'{name}', 'chat-{name}', now())"
    )
    return member, link


async def _granted_reviewer_asked(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "grant", "Grant wording.", cards_sent=False,
    )
    member, link = await _linked_without_decide(ready, world, "granted")
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert await _cards_for(ready, case.request, link) == "0"
    assert await _cards_for(ready, case.request, await _resume_link(ready, world)) == "1"
    role = new_id()
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{_RESUME_TENANT}', 'granted-reviewer', 'Reviewer', 'مراجع')"
    )
    await ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{role}', 'approval.decide')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{_RESUME_TENANT}', '{member}', '{role}', 'tenant')"
    )
    await world.desk.reviewers_changed(world.ctx)
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert await _cards_for(ready, case.request, link) == "1"


def test_a_refused_card_waits_on_the_stored_delay(ready: SimpleNamespace) -> None:
    """C1: a refusal before sending is a fault: attempts follow the delays, not every pass."""
    run(_refused_card_delay(ready))


async def _refused_card_delay(ready: SimpleNamespace) -> None:
    from datetime import timedelta

    from kazsocial.modules.flows.services import loop as flow_loop

    clock = [datetime.now(timezone.utc)]
    original = flow_loop._now
    flow_loop._now = lambda: clock[0]
    try:
        world = await _card_world(ready)
        case = await _waiting_card_run(
            ready, world, "refused-card", "Refused card wording.", cards_sent=False,
        )
        world.channel.down = True
        end = clock[0] + timedelta(hours=1)
        passes = 0
        while clock[0] < end:
            await world.flows._drain_cards(world.ctx)
            clock[0] += timedelta(seconds=1)
            passes += 1
        assert passes == 3600
        # Attempts at t = 0, 1, 3, 7, ... 2047: twelve in an hour, then a wait of 2048 s.
        assert world.channel.attempts == 12
        state = await world.flows._waiting(world.ctx, SimpleNamespace(id=case.run))
        assert state.card_attempts == 12
        assert state.card_next_attempt_at is not None
        assert await _run_state(ready, case.run) == "waiting_for_approval"
        world.channel.down = False
        clock[0] += timedelta(hours=2)
        await world.flows._drain_cards(world.ctx)
        assert len(world.channel.sent) == 1
    finally:
        flow_loop._now = original


def test_a_card_the_chat_app_refused_is_settled_and_reported(ready: SimpleNamespace) -> None:
    """C2: a refusal with a finish time is never retried, and the run is marked with why."""
    run(_refused_by_the_app(ready))


async def _seed_refused(session, case, link) -> None:
    await session.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, summary, actor_kind, started_at, finished_at) "
        "values (gen_random_uuid(), %s, 'channel.card', %s, %s, 'digest', 'refused', "
        "'seed', 'system', now(), now())",
        (
            UUID(_RESUME_TENANT), str(case.account),
            f"channel.card:{case.request}:{link}",
        ),
    )


async def _refused_by_the_app(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "app-refused", "App refused wording.", cards_sent=False,
    )
    link = await _resume_link(ready, world)
    await ready.app.transaction(world.ctx, lambda session: _seed_refused(session, case, link))
    await world.flows._drain_cards(world.ctx)
    assert world.channel.sent == []
    recorded = await ready.migrator.fetch_text(
        "select coalesce(card_last_error, '') || '|' || (cards_sent_at is not null)::text "
        f"from flow_runs where id = '{case.run}'"
    )
    assert recorded.endswith("|true")
    assert "refused" in recorded.lower()
    await world.flows._drain_cards(world.ctx)
    assert world.channel.attempts == 0


def test_the_card_retry_delay_grows_to_an_hour() -> None:
    from kazsocial.modules.flows.services import loop as flow_loop

    assert [flow_loop._card_retry_delay(n) for n in (1, 2, 3)] == [1.0, 2.0, 4.0]
    assert flow_loop._card_retry_delay(20) == 3600.0


def test_update_refuses_a_subject_flow_as_create_does(
    ready: SimpleNamespace, caplog,
) -> None:
    """One rule for create and update; a stored subject flow is reported, not silent."""
    run(_subject_flow(ready, caplog))


async def _subject_flow(ready: SimpleNamespace, caplog) -> None:
    import logging

    world = await _card_world(ready)
    case = await _card_facts(ready, world, "subject-flow", "Subject wording.")
    flow = Flow(
        id=FlowId(new_id()), name="subject", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, subject="support",
    )
    author = replace(world.ctx, permissions=frozenset({"behaviour.manage"}))
    with pytest.raises(PolicyRefused) as created:
        await world.flows.create(author, flow)
    assert created.value.policy_id == "flows.subject"
    with pytest.raises(PolicyRefused) as updated:
        await world.flows.update(author, flow)
    assert updated.value.policy_id == "flows.subject"
    await world.flows._store.create_flow(world.ctx, flow)
    with caplog.at_level(logging.WARNING, logger="kazsocial.modules.flows.services.loop"):
        matched = await world.flows.match(world.ctx, case.interaction)
    assert str(flow.id) not in [str(item) for item in matched]
    assert any(str(flow.id) in record.getMessage() for record in caplog.records), (
        [record.getMessage() for record in caplog.records]
    )


def test_a_channel_card_is_not_reconciled_through_a_network(
    ready: SimpleNamespace,
) -> None:
    """The effect's owner decides the adapter; a card is never asked of a network."""
    run(_card_reconcile_owner(ready))


async def _card_reconcile_owner(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _card_facts(ready, world, "card-owner", "Owner wording.")
    effect = new_id()
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, summary) values "
        f"('{effect}', '{_RESUME_TENANT}', 'channel.card', '{case.account}', "
        f"'channel.card:{new_id()}:{new_id()}', 'digest', 'unknown', 'a card')"
    )
    asked = []

    async def reconcile(*args, **kwargs):
        asked.append(args)

    world.sender.reconcile = reconcile
    host = Host(_Registry(world.sender), world.store, world.flows, world.flows._effects)
    with pytest.raises(PolicyRefused) as refused:
        await host.settle(world.ctx, "x.network", case.account, effect)
    assert refused.value.policy_id == "effects.reconcile"
    assert asked == []


def test_a_desk_is_bound_to_one_connection(ready: SimpleNamespace) -> None:
    """A desk never swaps its connection under a request it is handling."""
    run(_desk_bound_once(ready))


async def _desk_bound_once(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.channels.ports import ChannelConnection

    world = await _card_world(ready)
    first = world.desk.connection
    with pytest.raises(ConfigError):
        world.desk.connection = ChannelConnection(
            id=new_id(), kind=first.kind, name="other", adapter=first.adapter,
        )
    assert world.desk.connection.id == first.id


def test_a_card_is_not_sent_after_the_connection_is_disabled(
    ready: SimpleNamespace,
) -> None:
    """The connection and its option are read again before each card send."""
    run(_card_after_disable(ready))


async def _card_after_disable(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "disabled-card", "Disabled wording.", cards_sent=False,
    )
    await ready.migrator.execute(
        "update channel_connections set status = 'disabled' "
        f"where id = '{world.connection}'"
    )
    await world.flows._drain_card(world.ctx, await _waiting_run(world, case.run))
    assert world.channel.sent == []


def test_a_disabled_connection_that_commits_first_wins_over_the_card_write(
    ready: SimpleNamespace,
) -> None:
    """Two connections: the disable commits while the card write waits, and no card is sent."""
    run(_connection_removal_wins_the_card_write(ready))


async def _connection_removal_wins_the_card_write(ready: SimpleNamespace) -> None:
    import psycopg

    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "card-race", "Card race wording.", cards_sent=False,
    )
    waiting = await _waiting_run(world, case.run)
    holder = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=False,
    )
    task = None
    committed = False
    try:
        await holder.execute(
            "select set_config('kazsocial.tenant_id', %s, true)", (_RESUME_TENANT,),
        )
        await holder.execute(
            "select id from channel_connections where id = %s for update",
            (world.connection,),
        )
        task = asyncio.create_task(world.flows._drain_card(world.ctx, waiting))
        waited = False
        for _ in range(200):
            waiting_now = await ready.migrator.fetch_text(
                "select count(*)::text from pg_stat_activity "
                "where wait_event_type = 'Lock' and query like '%%channel_connections%%' "
                "and query like '%%for share%%'"
            )
            if waiting_now not in (None, "", "0"):
                waited = True
                break
            if task.done():
                break
            await asyncio.sleep(0.05)
        assert waited is True, "the card write never waited on the connection row"
        assert task.done() is False
        await holder.execute(
            "update channel_connections set status = 'disabled' where id = %s",
            (world.connection,),
        )
        await holder.commit()
        committed = True
        await asyncio.wait_for(task, 10)
    finally:
        if not committed:
            await holder.rollback()
        if task is not None and not task.done():
            task.cancel()
        await holder.close()
    assert world.channel.sent == [], "a card was sent after the disable committed"
    cards = await ready.migrator.fetch_text(
        "select count(*)::text from channel_approval_cards "
        f"where tenant_id = '{_RESUME_TENANT}' and channel = '{world.desk.connection.adapter}'"
    )
    assert cards == "0"


def test_a_flow_scoped_to_a_circuit_matches_only_that_circuits_use(
    ready: SimpleNamespace,
) -> None:
    """Circuit scope is the circuit that governs the use, not any row with that id.

    A flow scoped to the private-message circuit must not match a public mention,
    even though that circuit exists and is not archived.
    """
    run(_circuit_scope_by_use(ready))


async def _circuit_scope_by_use(ready: SimpleNamespace) -> None:
    from kazsocial.modules.flows.ports import LimitScope
    from kazsocial.modules.governor.ports import Circuit, CircuitId, CircuitMode, UseKind

    world = await _card_world(ready)
    case = await _card_facts(ready, world, "circuit-use", "Circuit wording.")
    mention = Circuit(
        id=CircuitId(new_id()), account_id=case.account, use=UseKind.MENTION,
        mode=CircuitMode.OPEN,
    )
    private = Circuit(
        id=CircuitId(new_id()), account_id=case.account, use=UseKind.PRIVATE_MESSAGE,
        mode=CircuitMode.OPEN,
    )
    setter = replace(world.ctx, permissions=frozenset({"settings.manage"}))
    await world.governor.save_circuit(setter, mention)
    await world.governor.save_circuit(setter, private)
    flows = {}
    for name, circuit in (("mention", mention), ("private", private)):
        flow = Flow(
            id=FlowId(new_id()), name=f"circuit-{name}", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id="flows.answer",
            approval=FlowApproval.AUTOMATIC, circuit_scope=LimitScope.ONE,
            circuit_id=circuit.id,
        )
        await world.flows._store.create_flow(world.ctx, flow)
        flows[name] = flow
    matched = {str(item) for item in await world.flows.match(world.ctx, case.interaction)}
    assert str(flows["mention"].id) in matched
    assert str(flows["private"].id) not in matched


def test_a_waiting_run_is_settled_from_the_stored_outcome(ready: SimpleNamespace) -> None:
    """Another delivery already stored the outcome; the waiting run is settled from it.

    It used to return early and stay waiting for ever, holding its slot.
    """
    run(_settled_from_stored(ready))


async def _settled_from_stored(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "stored-outcome", "Stored wording.", cards_sent=True,
    )
    member = await _reviewer(ready, _RESUME_TENANT, "stored-outcome")
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{case.request}', '{member}', 'approve', 'desk')"
    )
    effect = new_id()
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, summary) values "
        f"('{effect}', '{_RESUME_TENANT}', 'conversations.reply', '{case.account}', "
        f"'conversations.reply:{case.interaction}:1', 'digest', 'done', 'sent')"
    )
    await world.flows._publish_approved(world.ctx, case.interaction)
    assert world.sender.sent == []
    assert await _run_state(ready, case.run) == "done"


def test_an_exhausted_completion_ends_its_run_and_releases_the_slot(
    ready: SimpleNamespace,
) -> None:
    """After the bounded retries, the run gets an end state and its slot is released."""
    run(_exhausted_completion(ready))


async def _exhausted_completion(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "exhausted", "Exhausted wording.", cards_sent=True,
    )
    await ready.migrator.execute(
        f"update flow_runs set approval_request_id = null where id = '{case.run}'"
    )
    event = new_id()
    payload = (
        '{"status": "approved", "subject_id": "%s", "draft_id": "%s", "draft_version": 1}'
        % (case.interaction, case.draft)
    )
    await ready.migrator.execute(
        "insert into domain_events (id, tenant_id, event_type, aggregate_type, aggregate_id, "
        "actor_kind, payload, attempts) values "
        f"('{event}', '{_RESUME_TENANT}', 'approvals.decided', 'approval_request', "
        f"'{case.request}', 'system', '{payload}', 9)"
    )
    await world.flows._resume_completed(world.ctx)
    assert await _run_state(ready, case.run) == "failed"
    assert await ready.migrator.fetch_text(
        f"select count(*)::text from flow_answers where account_id = '{case.account}'"
    ) == "0"
    assert await ready.migrator.fetch_text(
        f"select status || ':' || last_error_code from domain_events where id = '{event}'"
    ) == "failed:no waiting run for the approval"


def test_a_refused_send_after_approval_ends_the_run_and_releases_the_slot(
    ready: SimpleNamespace,
) -> None:
    """A floor that refuses after the approval is a lasting refusal, not a stuck wait."""
    run(_refused_after_approval(ready))


async def _refused_after_approval(ready: SimpleNamespace) -> None:
    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "lasting-refusal", "Refused wording.", cards_sent=True,
    )
    member = await _reviewer(ready, _RESUME_TENANT, "lasting-refusal")
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{_RESUME_TENANT}', '{case.request}', '{member}', 'approve', 'desk')"
    )
    world.sender.mode = "refuse"
    await world.flows._resume_completed(world.ctx)
    assert world.sender.sent == []
    assert await _run_state(ready, case.run) == "refused"
    assert await ready.migrator.fetch_text(
        f"select count(*)::text from flow_answers where account_id = '{case.account}'"
    ) == "0"


def test_an_approval_that_completes_before_the_run_names_it_sends_once(
    ready: SimpleNamespace,
) -> None:
    """Race 11: the approval completes while the first worker is between steps.

    Two real Postgres connections: the first worker holds an advisory lock while
    it is parked after opening the request; a second connection cannot take it.
    The approval is then processed, and exactly one reply leaves.
    """
    run(_approval_before_named(ready))


async def _approval_before_named(ready: SimpleNamespace) -> None:
    import psycopg
    from kazsocial.modules.governor.ports import Outcome as GovernorOutcome

    world = await _card_world(ready)
    case = await _waiting_card_run(
        ready, world, "race-11", "Race eleven.", request=False, cards_sent=False,
    )
    record = await _card_record(world, case)
    asked = await world.governor.decide(
        world.ctx, record.proposed(), record.semantics.use, requires_approval=True,
    )
    assert asked.outcome is GovernorOutcome.ASK
    opened, release = asyncio.Event(), asyncio.Event()
    real_open = world.desk.open_request
    holder = {"conn": None, "calls": 0}

    async def paused_open(*args, **kwargs):
        holder["calls"] += 1
        request = await real_open(*args, **kwargs)
        if holder["calls"] != 1:
            return request
        holder["conn"] = await psycopg.AsyncConnection.connect(
            ready.vault._values[_APP_REF], autocommit=True,
        )
        await holder["conn"].execute(f"select pg_advisory_lock({_CARD_WORK_LOCK})")
        opened.set()
        await release.wait()
        await holder["conn"].execute(f"select pg_advisory_unlock({_CARD_WORK_LOCK})")
        await holder["conn"].close()
        return request

    world.desk.open_request = paused_open
    first = asyncio.create_task(world.flows._wait(world.ctx, record, asked))
    await opened.wait()
    other = await psycopg.AsyncConnection.connect(
        ready.vault._values[_APP_REF], autocommit=True,
    )
    try:
        taken = (await (await other.execute(
            f"select pg_try_advisory_lock({_CARD_WORK_LOCK})"
        )).fetchone())[0]
        assert taken is False, "the first worker's connection was not held"
        await other.execute(f"select pg_advisory_unlock({_CARD_WORK_LOCK})")
    finally:
        await other.close()
    member = await _reviewer(ready, _RESUME_TENANT, "race-11")
    await ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        "select '%s', '%s', id, '%s', 'approve', 'desk' from approval_requests "
        "where draft_id = '%s' and status = 'pending'"
        % (new_id(), _RESUME_TENANT, member, case.draft)
    )
    await world.flows._resume_completed(world.ctx)
    release.set()
    await first
    assert world.sender.sent.count(case.text) == 1, world.sender.sent

# ---- the real transport: PinnedHttpClient against a local server -----------


async def _serve(handler):
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


_HTTP_FAILURES = ("refused", "reset", "timeout", "truncated", "oversized", "redirect")
# A case that must finish keeps this. A busy PC meets it. Only "timeout" is
# meant to run out, and only after the headers have begun to leave.
_HTTP_KEEP_S = 10.0
# Long enough to connect and begin the headers on a busy PC. The server
# answers later than this whole deadline, and its wait grows with it.
_HTTP_TIMEOUT_S = 10.0


class _HttpSender:
    """A network adapter whose send goes through PinnedHttpClient to a local server."""

    def __init__(self, floors, url: str, *, follow: bool = False, timeout_s: float) -> None:
        self._floors = floors
        self._url = url
        self._follow = follow
        self._timeout_s = timeout_s
        self.calls = 0

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor_id, True) for floor_id in self._floors)

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del permit, account_id, in_reply_to
        from kazsocial.modules.security.adapters.http import PinnedHttpClient
        from kazsocial.modules.security.ports import OutboundRequest

        self.calls += 1
        await PinnedHttpClient().request(ctx, OutboundRequest(
            "POST", self._url, allow_http=True, allow_private=True,
            timeout_s=self._timeout_s, max_bytes=1024, body=b"hello",
            follow_checked_redirects=self._follow,
        ))
        return EffectResult(Outcome.DONE, content.extras["effect_id"])


async def _read_http_request(reader) -> bytes:
    """The request that arrived, headers and body, or what was left if it broke."""
    data = bytearray()
    while b"\r\n\r\n" not in data:
        chunk = await reader.read(65536)
        if not chunk:
            return bytes(data)
        data.extend(chunk)
    head, _, body = bytes(data).partition(b"\r\n\r\n")
    expected = 0
    for line in head.split(b"\r\n")[1:]:
        if line.lower().startswith(b"content-length:"):
            expected = int(line.split(b":", 1)[1].strip() or b"0")
    while len(body) < expected:
        chunk = await reader.read(65536)
        if not chunk:
            break
        body += chunk
    return head + b"\r\n\r\n" + body


async def _http_handler(name: str, received: list[bytes], *, wait_s: float = 0.0):
    async def handler(reader, writer):
        request = await _read_http_request(reader)
        if request.startswith(b"POST ") and b"\r\n\r\n" in request:
            received.append(request)
        if name == "reset":
            import socket
            import struct

            sock = writer.get_extra_info("socket")
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            writer.close()
            return
        if name == "timeout":
            await asyncio.sleep(wait_s)
            writer.close()
            return
        if name == "truncated":
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nshort")
            await writer.drain()
            writer.close()
            return
        if name == "oversized":
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 999999\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        if name == "redirect":
            writer.write(
                b"HTTP/1.1 302 Found\r\nLocation: http://169.254.169.254/\r\n"
                b"Content-Length: 0\r\n\r\n"
            )
            await writer.drain()
            writer.close()
            return

    return handler


@pytest.mark.parametrize("name", _HTTP_FAILURES)
def test_a_real_transport_failure_records_an_honest_outcome(
    ready: SimpleNamespace, name: str,
) -> None:
    """The whole route over the real pinned client: outcome, slot, and no second send.

    A refused connection is proven not sent. Everything after the request left,
    including a reset, a timeout, a truncated or oversized response, and a
    redirect to a refused address, is unknown and keeps the slot. Only the
    timeout is given a deadline that runs out, and the server already has the
    request by then. Every other case keeps a deadline a busy machine can meet.
    """
    run(_http_transport_cell(ready, name))


async def _http_transport_cell(ready: SimpleNamespace, name: str) -> None:
    received: list[bytes] = []
    deadline = _HTTP_TIMEOUT_S if name == "timeout" else _HTTP_KEEP_S
    # One second past the whole deadline, so a longer deadline still loses.
    wait_s = deadline + 1.0 if name == "timeout" else 0.0
    server = None
    if name == "refused":
        probe, port = await _serve(await _http_handler("reset", received))
        probe.close()
        await probe.wait_closed()
    else:
        server, port = await _serve(await _http_handler(name, received, wait_s=wait_s))
    try:
        world = await _delivery_world(ready, f"http-{name}", hold=False)
        floors = tuple(
            entry.id for entry in ready.started.registries.entries
            if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
        )
        sender = _HttpSender(
            floors, f"http://127.0.0.1:{port}/send", follow=name == "redirect",
            timeout_s=deadline,
        )
        world.flows._network = sender
        _run_id, result = await world.flows._send(
            world.ctx, world.interaction, world.draft, world.version, None,
            "flows.answer", "conversations.reply",
        )
        expected = Outcome.REFUSED if name == "refused" else Outcome.UNKNOWN
        assert result.outcome is expected, name
        if name != "refused":
            assert any(b"hello" in item for item in received), name
        assert await ready.migrator.fetch_text(
            "select status from effect_journal "
            f"where target = '{world.account_id}' order by created_at desc limit 1"
        ) == ("refused" if name == "refused" else "unknown"), name
        assert await ready.migrator.fetch_text(
            f"select count(*) from flow_answers where account_id = '{world.account_id}'"
        ) == ("0" if name == "refused" else "1"), name
        calls = sender.calls
        _run_id, again = await world.flows._send(
            world.ctx, world.interaction, world.draft, world.version, None,
            "flows.answer", "conversations.reply",
        )
        assert sender.calls == calls, f"{name}: a second attempt sent again"
        assert again.outcome is not Outcome.DONE
    finally:
        if server is not None:
            server.close()
            await server.wait_closed()


# ---- the route-by-violation matrix ------------------------------------------

_MATRIX_COUNT = [0]


class _MatrixSender:
    """A network adapter: floors, capabilities and the sends of the shared and outside actions."""

    def __init__(self, floors) -> None:
        self._floors = floors
        self.sent: list[str] = []
        self.refuse = False

    async def check(self, ctx, proposed):
        del ctx, proposed
        return tuple(FloorVerdict(floor, not self.refuse) for floor in self._floors)

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("x.network"), public_replies=True, private_messages=True,
            reply_window=True,
        )

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.sent.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="matrix-1")

    async def send_private(self, ctx, permit, account_id, person, content):
        del ctx, permit, account_id, person
        self.sent.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="matrix-2")

    async def like(self, ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to
        self.sent.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="matrix-3")

    async def note(self, ctx, permit, account_id, person, content):
        del ctx, permit, account_id, person
        self.sent.append(content.text)
        return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="matrix-4")


class _MatrixDrafter:
    async def draft_reply(self, ctx, request):
        del ctx, request
        return SimpleNamespace(text="A drafted reply.", language="en")


def _outside_matrix(base):
    """The built-in registries plus one outside module's public and private actions."""
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.options import Option
    from kazsocial.kernel.registry import Declaration, Registered, Registries

    like = Declaration("placeext.like", Bilingual("Like a post", "إعجاب بمنشور"))
    note = Declaration("placeext.note", Bilingual("Note a person", "ملاحظة شخص"))
    like_option = Option(
        "placeext.like.option", "placeext", Bilingual("Like a post", "إعجاب بمنشور"),
        "py:test_runtime_repair:_MatrixSender", action="placeext.like",
    )
    note_option = Option(
        "placeext.note.option", "placeext", Bilingual("Note a person", "ملاحظة شخص"),
        "py:test_runtime_repair:_MatrixSender", action="placeext.note",
    )
    return Registries((
        *base.entries,
        Registered(RegistryKind.ACTION_KINDS, like.id, "placeext", like),
        Registered(RegistryKind.PUBLIC_ACTIONS, like.id, "placeext", like),
        Registered(RegistryKind.FLOW_ACTIONS, like.id, "placeext", like),
        Registered(RegistryKind.OPTIONS, like_option.id, "placeext", like_option),
        Registered(RegistryKind.ACTION_KINDS, note.id, "placeext", note),
        Registered(RegistryKind.PRIVATE_ACTIONS, note.id, "placeext", note),
        Registered(RegistryKind.FLOW_ACTIONS, note.id, "placeext", note),
        Registered(RegistryKind.OPTIONS, note_option.id, "placeext", note_option),
    ))


async def _matrix_world(
    ready: SimpleNamespace, *, private: bool = False, label: str = "",
    action: str = "conversations.reply", outside: bool = False,
):
    """One isolated account, person, interaction and draft in the matrix tenant."""
    from kazsocial.modules.runtime.services.registry import AdapterRegistry

    _MATRIX_COUNT[0] += 1
    count = _MATRIX_COUNT[0]
    label = f"{label or 'cell'}-{count}"
    tenant, workspace = new_id(), new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'matrix-{count}', 'Matrix', 'مصفوفة', 'individual')"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, str(tenant), sqls.append,
    )
    await ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{tenant}', false);\n"
        f"{sqls[0]}\nreset kazsocial.tenant_id;"
    )
    registries = _outside_matrix(ready.started.registries) if outside else ready.started.registries
    if outside:
        from kazsocial.modules.profiles.services.profiles import install_rules

        await ready.migrator.execute(install_rules(registries, ready.started.modules))
        await ready.migrator.execute(
            "insert into profile_modules (id, tenant_id, module_id, enabled) values "
            f"('{new_id()}', '{tenant}', 'placeext', true)"
        )
        for option in ("placeext.like.option", "placeext.note.option"):
            await ready.migrator.execute(
                "insert into profile_options (id, tenant_id, option_id, enabled) values "
                f"('{new_id()}', '{tenant}', '{option}', true)"
            )
    ctx = Context(
        tenant_id=TenantId(UUID(str(tenant))), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id=label, workspace_id=UUID(str(workspace)),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=registries)
    now = datetime.now(timezone.utc)
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(str(workspace))),
        network=NetworkId("x.network"), external_id=f"acct-{label}-{uuid4().hex[:8]}", handle=label,
        status=AccountStatus.CONNECTED, connected_at=now, reply_window=ReplyWindow.NONE,
    ))
    person_id = await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"person-{label}", handle=label, first_seen=now, last_seen=now,
    ))
    conversation_id = None
    if private:
        conversation_id = await store.upsert_conversation(ctx, Conversation(
            id=ConversationId(new_id()), account_id=account_id, network=NetworkId("x.network"),
            external_id=f"thread-{label}", visibility=Visibility.PRIVATE,
            started_at=now, last_activity_at=now,
        ))
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=f"post-{label}",
        visibility=Visibility.PRIVATE if private else Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=person_id, text="hello", language="en",
        conversation_id=conversation_id,
    )
    await store.advance_intake(ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream="mentions", receive_via=IntakeReceive.POLLING,
        cursor=label, last_polled_at=now,
    ), (interaction,))
    draft_id = DraftId(new_id())
    await store.create_draft(ctx, Draft(
        id=draft_id, account_id=account_id, action=action,
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
        conversation_id=conversation_id,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text="First wording.", language="en",
        written_at=now, by_agent=True,
    ))
    floors = tuple(
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
    )
    sender = _MatrixSender(floors)
    config = {"database": ready.app}
    adapters = None
    if outside:
        adapters = AdapterRegistry(
            {"x.network": sender}, {},
            {"x.network": (
                ("placeext.like", "like", "in_reply_to"),
                ("placeext.note", "note", "person"),
                ("conversations.reply", "reply", "in_reply_to"),
                ("conversations.send_private", "send_private", "person"),
            )},
            {"x.network": "polling"},
        )
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), PostgresKillSwitch(config),
        _Rules(), None, store, sender, _Rules(), registries, ready.app, adapters,
    )
    flows = FlowService(
        PostgresFlowStore(config), store, registries, governor,
        EffectService(PostgresEffectJournal(config), PostgresKillSwitch(config), None),
        sender, drafting=_MatrixDrafter(), adapters=adapters, modules=ready.started.modules,
    )
    return SimpleNamespace(
        ready=ready, ctx=ctx, store=store, governor=governor, flows=flows, sender=sender,
        account_id=account_id, person_id=person_id, interaction=interaction,
        conversation_id=conversation_id, draft_id=draft_id, now=now, label=label,
        action=action, tenant=str(tenant), workspace=str(workspace),
        module="placeext" if outside else "networks.x",
    )


async def _matrix_post_key(world) -> str:
    return hashlib.sha256(
        f"{world.account_id}:{world.interaction.external_id}".encode(),
    ).hexdigest()


async def _matrix_record(world):
    draft = await world.store.get_draft(world.ctx, world.draft_id)
    version = (await world.store.versions(world.ctx, world.draft_id))[-1]
    return await world.flows._record(
        world.ctx, world.interaction, draft, version, None, draft.action,
        flow_action="flows.answer",
    )


async def _route_reply_now(world):
    await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)


async def _route_send_private(world):
    await world.flows.send_private(
        world.ctx, world.account_id, world.person_id, world.draft_id,
    )


async def _route_automatic(world, action: str = "flows.answer"):
    if not await world.flows._store.list_flows(world.ctx, status=FlowStatus.ACTIVE):
        named = getattr(world, "policy_flow", None)
        await world.flows._store.create_flow(world.ctx, Flow(
            id=FlowId(new_id()), name=f"auto-{world.label}", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id=action,
            approval=FlowApproval.POLICY if named is not None else FlowApproval.AUTOMATIC,
            approval_policy_id=named,
        ))
    await world.flows.run(world.ctx, world.interaction.id)


async def _route_automatic_reply(world):
    await _route_automatic(world, "flows.answer")


async def _route_automatic_private(world):
    await _route_automatic(world, "flows.send_private")


async def _route_module_public(world):
    await _route_automatic(world, "placeext.like")


async def _route_module_private(world):
    await _route_automatic(world, "placeext.note")


async def _matrix_waiting(world):
    """Open a request, store the waiting run, and return the parts a violation needs."""
    from kazsocial.modules.conversations.ports import ProposedAction
    from kazsocial.modules.governor.ports import UseKind

    draft = await world.store.get_draft(world.ctx, world.draft_id)
    version = (await world.store.versions(world.ctx, world.draft_id))[-1]
    proposed = ProposedAction(
        action=draft.action, account_id=world.interaction.account_id,
        interaction_id=world.interaction.id, person_id=world.interaction.person_id,
        text=version.text, draft_id=draft.id, draft_version=version.number,
    )
    asked = await world.governor.decide(
        world.ctx, proposed, UseKind.MENTION, requires_approval=True,
    )
    request = await world.governor._open_request(
        world.ctx, proposed, draft.id, version.number,
    )
    answer = FlowAnswer(
        id=new_id(), account_id=world.account_id, post_key=await _matrix_post_key(world),
    )
    waiting = FlowRun(
        id=FlowRunId(new_id()), flow_id=None, action_id="flows.answer",
        status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
        interaction_id=world.interaction.id, account_id=world.account_id,
        person_id=world.person_id, draft_id=world.draft_id, decision_id=asked.id,
        answer_id=answer.id,
    )
    await world.flows._store.start_reply(world.ctx, waiting, answer)
    await world.flows._store.set_waiting_request(world.ctx, waiting.id, request, None)
    await world.flows._store.mark_cards_sent(world.ctx, waiting.id)
    return SimpleNamespace(
        ask=asked, request=request, waiting=waiting, proposed=proposed,
    )


async def _matrix_approve(world, request) -> None:
    member = await _reviewer(world.ready, world.tenant, f"m-{world.label}")
    await world.ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{world.tenant}', '{request}', '{member}', 'approve', 'desk')"
    )


async def _route_approved(world):
    parts = await _matrix_waiting(world)
    world.request = parts.request
    world.waiting = parts.waiting
    await _matrix_approve(world, parts.request)
    hook = getattr(world, "before_publish", None)
    if hook is not None:
        await hook(world)
    await world.flows._publish_approved(world.ctx, world.interaction.id)


async def _route_recovered(world):
    from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
    from kazsocial.modules.governor.ports import UseKind

    parts = await _matrix_waiting(world)
    world.request = parts.request
    world.waiting = parts.waiting
    await _matrix_approve(world, parts.request)
    allowed = await world.governor.decide(
        world.ctx, parts.proposed, UseKind.MENTION, requires_approval=True,
    )
    assert allowed.outcome is GovernorOutcome.ALLOW
    assert await world.governor._claim_approval(world.ctx, allowed)
    world.claimed = allowed
    hook = getattr(world, "after_claim", None)
    if hook is not None:
        await hook(world)
    await world.flows._recover_approved(
        world.ctx, world.interaction.id, {"draft_id": str(world.draft_id)}, parts.request,
    )


#: route -> (call, private world, draft action, text that must leave once, outside module)
_ROUTES = {
    "automatic": (_route_automatic_reply, False, "conversations.reply", "A drafted reply.", False),
    "automatic_private": (
        _route_automatic_private, True, "conversations.send_private", "A drafted reply.", False,
    ),
    "reply_now": (_route_reply_now, False, "conversations.reply", "First wording.", False),
    "send_private": (
        _route_send_private, True, "conversations.send_private", "First wording.", False,
    ),
    "module_public": (_route_module_public, False, "placeext.like", "A drafted reply.", True),
    "module_private": (_route_module_private, True, "placeext.note", "A drafted reply.", True),
    "approved": (_route_approved, False, "conversations.reply", "First wording.", False),
    "recovered": (_route_recovered, False, "conversations.reply", "First wording.", False),
}

#: The routes that go through a waiting run.
_WAITING_ROUTES = ("approved", "recovered")


async def _v_opted_out(world):
    await world.ready.migrator.execute(
        f"update conv_people set tags = array['never_reply']::text[] "
        f"where id = '{world.person_id}'"
    )


async def _v_restricted(world):
    await world.ready.migrator.execute(
        f"update conv_people set restricted = true where id = '{world.person_id}'"
    )


async def _v_deleted(world):
    await world.ready.migrator.execute(
        f"update conv_interactions set deleted_on_network_at = now() "
        f"where id = '{world.interaction.id}'"
    )


async def _v_module_off(world):
    await world.ready.migrator.execute(
        "update profile_modules set enabled = false "
        f"where tenant_id = '{world.tenant}' and module_id = '{world.module}'"
    )


async def _v_option_off(world):
    from kazsocial.modules.profiles.ports import option_for_action

    option = option_for_action(world.ready.started.registries if world.action in (
        "conversations.reply", "conversations.send_private",
    ) else _outside_matrix(world.ready.started.registries), world.action)
    await world.ready.migrator.execute(
        "update profile_options set enabled = false "
        f"where tenant_id = '{world.tenant}' and option_id = '{option}'"
    )


async def _v_connection_off(world):
    await world.ready.migrator.execute(
        f"update conv_accounts set status = 'disconnected' where id = '{world.account_id}'"
    )


async def _v_floor_refused(world):
    world.sender.refuse = True


async def _v_stop_switch(world):
    await world.ready.migrator.execute(
        "insert into kill_switches (id, tenant_id, scope, scope_id, engaged, engaged_at) "
        f"values ('{new_id()}', '{world.tenant}', 'tenant', '{world.tenant}', true, now()) "
        "on conflict (tenant_id, scope, scope_id) do update set engaged = true"
    )


async def _v_wrong_draft(world):
    other = DraftId(new_id())
    await world.store.create_draft(world.ctx, Draft(
        id=other, account_id=world.account_id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=world.now, in_reply_to=None,
    ), DraftVersion(
        id=new_id(), draft_id=other, number=1, text="Another draft.", language="en",
        written_at=world.now, by_agent=True,
    ))
    world.draft_id = other


async def _v_wrong_account(world):
    other = await world.store.save_account(world.ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(world.workspace)),
        network=NetworkId("x.network"), external_id=f"other-{world.label}-{uuid4().hex[:8]}", handle="other",
        status=AccountStatus.CONNECTED, connected_at=world.now, reply_window=ReplyWindow.NONE,
    ))
    world.account_id = other


async def _v_closed_window(world):
    await world.ready.migrator.execute(
        f"update conv_threads set reply_window_ends_at = now() - interval '1 hour' "
        f"where id = '{world.conversation_id}'"
    )
    await world.ready.migrator.execute(
        f"update conv_accounts set reply_window = 'timed' where id = '{world.sent_account}'"
    )


async def _policy_flow(world, named) -> None:
    from kazsocial.modules.governor.ports import ApprovalPolicyId

    world.policy_flow = ApprovalPolicyId(UUID(str(named)))


async def _a_policy(world, policy) -> None:
    await world.ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver, account_id) "
        f"values ('{policy}', '{world.tenant}', '{world.action}', 1, 0, false, "
        f"'{world.account_id}')"
    )


async def _v_other_policy(world):
    from kazsocial.modules.conversations.ports import ProposedAction

    named, other = new_id(), new_id()
    await _a_policy(world, other)
    await _a_policy(world, named)
    if world.route in _WAITING_ROUTES:
        member = await _reviewer(world.ready, world.tenant, f"p-{world.label}")
        request = new_id()
        draft = await world.store.get_draft(world.ctx, world.draft_id)
        version = (await world.store.versions(world.ctx, world.draft_id))[-1]
        await world.ready.migrator.execute(
            "insert into approval_requests (id, tenant_id, policy_id, workspace_id, "
            "subject_type, subject_id, draft_id, draft_version, requested_by_kind, "
            "required_approvals, expires_at, summary, action, subject_digest, account_id, "
            "status, created_at) values ("
            f"'{request}', '{world.tenant}', '{other}', '{world.workspace}', 'thread', "
            f"'{world.interaction.id}', '{draft.id}', {version.number}, 'agent', 1, "
            "now() + interval '1 day', 'older', "
            f"'{draft.action}', 'digest', '{world.account_id}', 'pending', "
            "now() - interval '1 hour')"
        )
        await world.ready.migrator.execute(
            "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, "
            f"channel) values ('{new_id()}', '{world.tenant}', '{request}', '{member}', "
            "'approve', 'desk')"
        )
        await _name_the_flow(world, named)
        return
    request = await world.governor._open_request(world.ctx, ProposedAction(
        action=world.action, account_id=world.account_id,
        interaction_id=world.interaction.id, person_id=world.person_id,
        text="First wording.",
    ), world.draft_id, 1, named_policy=other)
    await _matrix_approve(world, request)
    await _policy_flow(world, named)
    await _ensure_policy_flow(world)


async def _v_approval_missing(world):
    named = new_id()
    await _a_policy(world, named)
    if world.route in _WAITING_ROUTES:
        await _name_the_flow(world, named)
        return
    await _policy_flow(world, named)
    await _ensure_policy_flow(world)


async def _name_the_flow(world, named) -> None:
    """Give the waiting run's flow the named policy, as a later edit would."""
    flow_id = FlowId(new_id())
    await world.flows._store.create_flow(world.ctx, Flow(
        id=flow_id, name=f"policy-{world.label}", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id=str(world.waiting.action_id),
        approval=FlowApproval.POLICY, approval_policy_id=named,
    ))
    await world.ready.migrator.execute(
        f"update flow_runs set flow_id = '{flow_id}', approval_policy_id = '{named}' "
        f"where id = '{world.waiting.id}'"
    )


def _flow_action(world) -> str:
    """The flow action a draft action belongs to. A module action is its own."""
    if world.action == "conversations.send_private":
        return "flows.send_private"
    if world.action == "conversations.reply":
        return "flows.answer"
    return world.action


async def _ensure_policy_flow(world) -> None:
    if world.route == "automatic":
        return
    await world.flows._store.create_flow(world.ctx, Flow(
        id=FlowId(new_id()), name=f"policy-{world.label}", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id=_flow_action(world),
        approval=FlowApproval.POLICY, approval_policy_id=world.policy_flow,
    ))


async def _v_approved_newer_version(world):
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=world.draft_id, number=2, text="Second wording.",
        language="en", written_at=datetime.now(timezone.utc), by_agent=True,
    ))


async def _v_recovered_newer_version(world):
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=world.draft_id, number=2, text="Second wording.",
        language="en", written_at=datetime.now(timezone.utc), by_agent=True,
    ))


async def _v_recovered_changed_text(world):
    await world.ready.migrator.execute(
        f"update governor_decisions set content_digest = 'another text' "
        f"where id = '{world.claimed.id}'"
    )


_VIOLATIONS = (
    "wrong_account", "wrong_draft", "newer_version", "changed_text",
    "opted_out", "restricted", "deleted", "module_off", "option_off",
    "connection_off", "floor_refused", "closed_window", "stop_switch",
    "approval_missing", "other_policy", "foreign_permit",
)

#: route -> violation -> the function that applies it (it may run the route itself)
_APPLIED = {
    "automatic": {
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "stop_switch": _v_stop_switch, "other_policy": _v_other_policy,
        "approval_missing": _v_approval_missing,
    },
    "automatic_private": {
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "closed_window": _v_closed_window, "stop_switch": _v_stop_switch,
        "other_policy": _v_other_policy, "approval_missing": _v_approval_missing,
    },
    "reply_now": {
        "wrong_draft": _v_wrong_draft, "opted_out": _v_opted_out,
        "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "stop_switch": _v_stop_switch, "other_policy": _v_other_policy,
        "approval_missing": _v_approval_missing,
    },
    "send_private": {
        "wrong_account": _v_wrong_account, "wrong_draft": _v_wrong_draft,
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "closed_window": _v_closed_window, "stop_switch": _v_stop_switch,
        "other_policy": _v_other_policy, "approval_missing": _v_approval_missing,
    },
    "module_public": {
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "stop_switch": _v_stop_switch, "other_policy": _v_other_policy,
        "approval_missing": _v_approval_missing,
    },
    "module_private": {
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "closed_window": _v_closed_window, "stop_switch": _v_stop_switch,
        "other_policy": _v_other_policy, "approval_missing": _v_approval_missing,
    },
    "approved": {
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "stop_switch": _v_stop_switch, "newer_version": _v_approved_newer_version,
        "changed_text": _v_approved_newer_version, "other_policy": _v_other_policy,
        "approval_missing": _v_approval_missing,
    },
    "recovered": {
        "opted_out": _v_opted_out, "restricted": _v_restricted, "deleted": _v_deleted,
        "module_off": _v_module_off, "option_off": _v_option_off,
        "connection_off": _v_connection_off, "floor_refused": _v_floor_refused,
        "stop_switch": _v_stop_switch, "newer_version": _v_recovered_newer_version,
        "changed_text": _v_recovered_changed_text, "other_policy": _v_other_policy,
        "approval_missing": _v_approval_missing,
    },
}

#: violation -> the refusal that belongs to it. A cell refused otherwise fails.
_BELONGS = {
    "wrong_account": {"flows.send_private"},
    "wrong_draft": {"flows.draft", "flows.send_private"},
    "newer_version": {"approval", "approval.superseded", "governor.permit"},
    "changed_text": {"approval", "approval.superseded", "governor.permit"},
    "opted_out": {"conversations.floor.private_opt_out", "conversations.person.restricted"},
    "restricted": {"conversations.person.restricted"},
    "deleted": {"flows.deleted"},
    "module_off": {"feature"},
    "option_off": {"feature"},
    "connection_off": {"feature"},
    "floor_refused": set(),
    "closed_window": {
        "conversations.floor.reply_window", "flows.send_private", "runtime.dispatch",
    },
    "stop_switch": {"stop_all", "KillSwitchEngaged"},
    "approval_missing": {"approval", "approval.request"},
    "other_policy": {"approval", "approval.request", "approval.stale"},
}

#: The cells that cannot exist, named with the reason. They are not tests.
_IMPOSSIBLE: dict[str, dict[str, str]] = {}


def _impossible(route: str, violation: str, reason: str) -> None:
    _IMPOSSIBLE.setdefault(route, {})[violation] = reason


for _route, (_call, _private, _action, _text, _outside) in _ROUTES.items():
    _impossible(
        _route, "foreign_permit",
        "no public entry point takes a permit; the governor issues it for the "
        "record, and the journal's field binding is proved in tests/test_effect_permit.py",
    )
    if _route != "send_private":
        _impossible(
            _route, "wrong_account",
            "only send_private takes an account id; every other record takes the "
            "interaction's account",
        )
    if _route not in ("reply_now", "send_private"):
        _impossible(
            _route, "wrong_draft",
            "only reply_now and send_private take a draft id",
        )
    if _route not in ("approved", "recovered"):
        _impossible(_route, "newer_version", "no approval fixes a version on this route")
        _impossible(_route, "changed_text", "no decision binds old text on this route")
    if _route not in ("automatic_private", "send_private", "module_private"):
        _impossible(
            _route, "closed_window", "the reply window is a private-message rule",
        )

#: Every (route, violation), each proved or named impossible, once.
_CELLS = [(route, violation) for route in _ROUTES for violation in _VIOLATIONS]
_PROVED = [(route, violation) for route, violation in _CELLS if violation in _APPLIED[route]]


def test_every_matrix_cell_is_proved_or_named_impossible() -> None:
    """The list is complete: no cell is forgotten, and none is both."""
    for route, violation in _CELLS:
        proved = violation in _APPLIED[route]
        impossible = violation in _IMPOSSIBLE[route]
        assert proved != impossible, (route, violation)
    for route, cells in _IMPOSSIBLE.items():
        for violation, reason in cells.items():
            assert reason, (route, violation)
            assert (route, violation) in _CELLS


def test_the_impossible_cells_are_not_counted_as_passes() -> None:
    """Only the proved cells are parametrised, so an impossible one cannot pass silently."""
    assert len(_PROVED) + sum(len(cells) for cells in _IMPOSSIBLE.values()) == len(_CELLS)
    assert all(route not in _IMPOSSIBLE or violation not in _IMPOSSIBLE[route]
               for route, violation in _PROVED)


@pytest.mark.parametrize("route,violation", _PROVED, ids=[f"{r}-{v}" for r, v in _PROVED])
def test_a_matrix_cell_sends_nothing(
    ready: SimpleNamespace, route: str, violation: str,
) -> None:
    run(_matrix_refusal(ready, route, violation))


async def _matrix_refusal(ready: SimpleNamespace, route: str, violation: str) -> None:
    call, private, action, _text, outside = _ROUTES[route]
    world = await _matrix_world(
        ready, private=private, label=f"{route}-{violation}", action=action, outside=outside,
    )
    world.sent_account = world.account_id
    world.route = route
    apply = _APPLIED[route][violation]
    world.before_publish = None
    world.after_claim = None
    if route == "recovered":
        world.after_claim = apply
        apply = None
    elif route == "approved":
        world.before_publish = apply
        apply = None
    caught = None
    try:
        if apply is not None:
            await apply(world)
        await call(world)
    except (PolicyRefused, KillSwitchEngaged) as exc:
        caught = exc
    statuses = [
        str(await ready.migrator.fetch_text(
            f"select status from flow_runs where id = '{row.id}'"
        ))
        for row in await world.flows._store.runs_for_interaction(
            world.ctx, world.interaction.id,
        )
    ]
    slot = await ready.migrator.fetch_text(
        f"select count(*) from flow_answers where account_id = '{world.sent_account}'"
    )
    if caught is not None:
        marker = getattr(caught, "policy_id", None) or type(caught).__name__
    elif "waiting_for_approval" in statuses:
        marker = "waiting"
    else:
        marker = "refused"
    kept = "waiting_for_approval" in statuses
    allowed = set(_BELONGS[violation])
    if route == "recovered":
        allowed.add("refused")
    if violation == "floor_refused":
        allowed = {
            entry.id for entry in ready.started.registries.entries
            if entry.kind is RegistryKind.FLOORS and entry.module == "networks.x"
        } | {"refused"}
    assert marker in allowed, (route, violation, marker)
    assert world.sender.sent == [], (route, violation)
    assert "done" not in statuses, (route, violation, statuses)
    assert "unknown" not in statuses, (route, violation, statuses)
    assert await ready.migrator.fetch_text(
        "select count(*) from effect_journal "
        f"where target = '{world.sent_account}' and status in ('pending', 'running', 'done')"
    ) == "0", (route, violation)
    requested = await ready.migrator.fetch_text(
        "select coalesce(string_agg(distinct action, ','), '') from approval_requests "
        f"where subject_id = '{world.interaction.id}'"
    )
    assert set(filter(None, str(requested).split(","))) <= {world.action}, (
        route, violation, requested,
    )
    if kept:
        assert "waiting_for_approval" in statuses, (route, violation, statuses)
        assert slot == "1", (route, violation, slot)
    else:
        assert "waiting_for_approval" not in statuses, (route, violation, statuses)
        assert slot == "0", (route, violation, slot)


def test_a_private_draft_of_one_account_is_not_a_public_reply_of_another(
    ready: SimpleNamespace,
) -> None:
    """Third 2: the pair the matrix cells cannot make. A private draft of A, a public
    interaction of B, on the same tenant. Nothing is sent and no slot is claimed."""
    run(_cross_account_draft(ready))


async def _cross_account_draft(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import PolicyRefused
    from kazsocial.kernel.ids import WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, ConversationId, IntakeCursor,
        IntakeReceive, Interaction, InteractionId, NetworkId, NetworkPerson, NetworkPersonId,
        ReplyWindow, Visibility,
    )

    world = await _matrix_world(ready, private=True, label="cross-account")
    now = datetime.now(timezone.utc)
    other_account = await world.store.save_account(world.ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(world.ctx.workspace_id),
        network=NetworkId("x.network"), external_id=f"acct-other-{uuid4().hex[:8]}", handle="other",
        status=AccountStatus.CONNECTED, connected_at=now, reply_window=ReplyWindow.NONE,
    ))
    other_person = await world.store.upsert_person(world.ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=other_account, network=NetworkId("x.network"),
        external_user_id="person-other", handle="other", first_seen=now, last_seen=now,
    ))
    other_interaction = Interaction(
        id=InteractionId(new_id()), account_id=other_account, network=NetworkId("x.network"),
        kind="conversations.mention", external_id="post-other", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=other_person, text="public hello",
        language="en",
    )
    await world.store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=other_account, stream="mentions",
        receive_via=IntakeReceive.POLLING, cursor="cross", last_polled_at=now,
    ), (other_interaction,))
    with pytest.raises(PolicyRefused):
        await world.flows.reply_now(world.ctx, other_interaction.id, world.draft_id)
    assert world.sender.sent == []
    assert await ready.migrator.fetch_text(
        f"select count(*) from flow_answers where account_id = '{world.account_id}'"
    ) == "0"


@pytest.mark.parametrize("route", sorted(_ROUTES))
def test_an_allowed_route_sends_once(
    ready: SimpleNamespace, base_rules: None, route: str,
) -> None:
    run(_matrix_allowed(ready, route))


async def _matrix_allowed(ready: SimpleNamespace, route: str) -> None:
    call, private, action, text, outside = _ROUTES[route]
    world = await _matrix_world(
        ready, private=private, label=f"allow-{route}", action=action, outside=outside,
    )
    world.route = route
    await call(world)
    assert world.sender.sent == [text], route
    assert await ready.migrator.fetch_text(
        "select count(*) from effect_journal "
        f"where target = '{world.account_id}' and status = 'done'"
    ) == "1", route


_INTAKE_ORDER_TENANT = "00000000-0000-7000-8000-0000000002a1"
_INTAKE_ORDER_WORKSPACE = "00000000-0000-7000-8000-0000000002a2"
_INTAKE_ORDER_LOCK = 1401


def test_intake_writes_people_in_one_fixed_order(ready: SimpleNamespace) -> None:
    """Two workers with the same people in another order must not deadlock."""
    run(_intake_order(ready, "conv_people", "external_user_id", "people"))


def test_intake_writes_threads_in_one_fixed_order(ready: SimpleNamespace) -> None:
    """Two workers with the same threads in another order must not deadlock."""
    run(_intake_order(ready, "conv_threads", "external_id", "threads"))


async def _intake_order(ready: SimpleNamespace, table: str, column: str, label: str) -> None:
    """The failure: each call upserts in its batch's order, so one holds A and
    wants B while the other holds B and wants A, and Postgres aborts one.

    The trigger takes a transaction lock on each row's external id, and both
    workers wait for each other at their first row, so the interleaving is
    forced by locks, not by timing.
    """
    ctx, store = await _skip_org(
        ready, _INTAKE_ORDER_TENANT, _INTAKE_ORDER_WORKSPACE, f"intake-order-{label}"
    )
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-order-{label}-{uuid4().hex[:8]}", handle="order",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    suffix = uuid4().hex[:6]
    people = tuple(
        NetworkPerson(
            id=NetworkPersonId(new_id()), account_id=account, network=NetworkId("x.network"),
            external_user_id=f"order-{suffix}-{name}", handle=name,
            first_seen=now, last_seen=now,
        )
        for name in ("a", "b")
    )
    conversations = tuple(
        Conversation(
            id=ConversationId(new_id()), account_id=account, network=NetworkId("x.network"),
            external_id=f"thread-{suffix}-{name}", visibility=Visibility.PUBLIC,
            started_at=now, last_activity_at=now,
        )
        for name in ("a", "b")
    )
    await ready.migrator.execute("drop sequence if exists kazsocial_test_intake_arrivals")
    await ready.migrator.execute("create sequence kazsocial_test_intake_arrivals")
    await ready.migrator.execute(
        "grant usage, select on sequence kazsocial_test_intake_arrivals to kazsocial_app"
    )
    await ready.migrator.execute(
        "create or replace function kazsocial_test_intake_order() returns trigger "
        "language plpgsql as $$ begin "
        "if current_setting('kazsocial.test.intake_order', true) is distinct from 'arrived' then "
        "perform set_config('kazsocial.test.intake_order', 'arrived', true); "
        "perform nextval('kazsocial_test_intake_arrivals'); "
        "while (select last_value from kazsocial_test_intake_arrivals) < 2 loop "
        "perform pg_sleep(0.005); end loop; end if; "
        f"perform pg_advisory_xact_lock({_INTAKE_ORDER_LOCK}, hashtext(new.{column})); "
        "return new; end $$"
    )
    await ready.migrator.execute(f"drop trigger if exists kazsocial_test_intake_order on {table}")
    await ready.migrator.execute(
        f"create trigger kazsocial_test_intake_order before insert on {table} "
        "for each row execute function kazsocial_test_intake_order()"
    )

    def cursor(stream: str) -> IntakeCursor:
        return IntakeCursor(
            id=new_id(), account_id=account, stream=stream,
            receive_via=IntakeReceive.POLLING, cursor="1", last_polled_at=now,
        )

    forward = dict(
        people=people if table == "conv_people" else (),
        conversations=conversations if table == "conv_threads" else (),
    )
    backward = dict(
        people=tuple(reversed(people)) if table == "conv_people" else (),
        conversations=tuple(reversed(conversations)) if table == "conv_threads" else (),
    )
    first = asyncio.create_task(store.advance_intake(ctx, cursor(f"{label}-1"), (), **forward))
    second = asyncio.create_task(store.advance_intake(ctx, cursor(f"{label}-2"), (), **backward))
    try:
        results = await asyncio.gather(first, second, return_exceptions=True)
    finally:
        await ready.migrator.execute(f"drop trigger if exists kazsocial_test_intake_order on {table}")
        await ready.migrator.execute("drop function if exists kazsocial_test_intake_order()")
        await ready.migrator.execute("drop sequence if exists kazsocial_test_intake_arrivals")
    failures = [result for result in results if isinstance(result, BaseException)]
    assert not failures, failures


_CLAIM_TENANT = "00000000-0000-7000-8000-0000000003a1"
_CLAIM_WORKSPACE = "00000000-0000-7000-8000-0000000003a2"


def test_an_expired_claim_cannot_finish_over_the_new_holder(ready: SimpleNamespace) -> None:
    """Third 34: a token and a lease. The old holder cannot complete or renew.

    Two connections race the old holder's finish against a new claim. Never
    both: either the finish wins and the row is done, or the claim wins and
    the old token matches nothing.
    """
    run(_expired_claim(ready))


async def _claim_world(ready: SimpleNamespace, label: str):
    ctx, store = await _skip_org(
        ready, _CLAIM_TENANT, _CLAIM_WORKSPACE, f"claim-{label}"
    )
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id=f"acct-claim-{label}-{uuid4().hex[:8]}", handle="claim",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    external = f"claim-{label}-{uuid4().hex[:6]}"
    await _private_intake(store, ctx, account, external, "claim words", now)
    return ctx, store, account, external


async def _expired_claim(ready: SimpleNamespace) -> None:
    ctx, store, account, external = await _claim_world(ready, "token")
    first = await store.claim_intake_work(ctx, account, ())
    assert first is not None
    await ready.migrator.execute(
        "update conv_intake_work set claim_expires_at = now() - interval '1 second' "
        f"where tenant_id = '{_CLAIM_TENANT}' and interaction_id = '{first.interaction_id}'"
    )
    assert await store.renew_intake_work(ctx, first) is False
    barrier = asyncio.Barrier(2)

    async def old_finish():
        await barrier.wait()
        return await store.finish_intake_work(ctx, first)

    async def new_claim():
        await barrier.wait()
        return await store.claim_intake_work(ctx, account, ())

    finished, claimed = await asyncio.gather(old_finish(), new_claim())
    assert not (finished and claimed is not None)
    if claimed is not None:
        assert claimed.token != first.token
        assert await store.finish_intake_work(ctx, first) is False
        assert await store.finish_intake_work(ctx, claimed) is True
    assert await ready.migrator.fetch_text(
        "select status from conv_intake_work "
        f"where tenant_id = '{_CLAIM_TENANT}' and interaction_id = '{first.interaction_id}'"
    ) == "done"


def test_failed_intake_work_retries_with_increasing_delays_then_stays_failed(
    ready: SimpleNamespace,
) -> None:
    """Third 34: bounded retries with growing waits, then a state an administrator reads."""
    run(_bounded_retries(ready))


async def _bounded_retries(ready: SimpleNamespace) -> None:
    ctx, store, account, external = await _claim_world(ready, "retry")
    delays: list[float] = []
    for attempt in range(1, 9):
        await ready.migrator.execute(
            "update conv_intake_work set next_attempt_at = now() - interval '1 second' "
            "where status = 'pending'"
        )
        claim = await store.claim_intake_work(ctx, account, ())
        assert claim is not None, attempt
        # The store sets the wait by the database's clock, so that clock measures it.
        before = await ready.app.transaction(
            ctx, lambda session: session.fetch_value("select clock_timestamp()"),
        )
        status = await store.release_intake_work(ctx, claim, error=f"boom-{attempt}")
        row = await ready.app.transaction(ctx, lambda session: session.fetch_one(
            "select status, attempts, next_attempt_at, last_error from conv_intake_work "
            "where interaction_id = %s", (claim.interaction_id,),
        ))
        assert int(row["attempts"]) == attempt
        assert row["last_error"] == f"boom-{attempt}"
        if attempt < 8:
            assert status.value == "pending"
            delay = (row["next_attempt_at"] - before).total_seconds()
            delays.append(delay)
            assert 0.5 <= delay <= 2 ** (attempt - 1) + 5, (attempt, delay)
        else:
            assert status.value == "failed"
            assert row["next_attempt_at"] is None
    assert delays == sorted(delays) and len(set(delays)) == len(delays)
    assert await store.claim_intake_work(ctx, account, ()) is None


def test_an_idle_account_retries_without_a_new_message(ready: SimpleNamespace) -> None:
    """Third 34: the worker retries stored pending work after its delay.

    The account receives no new message and is not polled again.
    """
    run(_idle_retry(ready))


async def _idle_retry(ready: SimpleNamespace) -> None:
    ctx, store, account, external = await _claim_world(ready, "idle")
    flows = _FailOnce()
    host = Host(_Registry(_Poll(())), store, flows)
    assert await _work(ctx, host, flows) == 0
    assert (await _work_status(ready, ctx, account))[external] == "pending"
    await ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = now() - interval '1 second' "
        "where status = 'pending'"
    )
    assert await _work(ctx, host, flows) == 1
    assert (await _work_status(ready, ctx, account))[external] == "done"


_WAKE_TENANT = "00000000-0000-7000-8000-0000000003b1"
_WAKE_WORKSPACE = "00000000-0000-7000-8000-0000000003b2"


class _Hook:
    """A webhook-only adapter that accepts and returns one interaction."""

    def __init__(self, item) -> None:
        self.item = item
        self.received = 0

    def intake(self, network_id: str) -> str:
        del network_id
        return "webhook"

    def network(self, network_id: str):
        del network_id
        return self

    async def verify_webhook(self, headers, body) -> bool:
        del headers, body
        return True

    async def receive(self, headers, body):
        del headers, body
        self.received += 1
        return (self.item,)


def test_a_request_path_only_stores_and_wakes(ready: SimpleNamespace) -> None:
    """Poll, webhook and the desk's receive never run completion work.

    Each stores what it read and calls the wake; the worker's pass is what
    resumes, sends and hands on. The desk test proves it for a decision.
    """
    run(_request_path_wakes(ready))


async def _request_path_wakes(ready: SimpleNamespace) -> None:
    ctx, store = await _skip_org(ready, _WAKE_TENANT, _WAKE_WORKSPACE, "wake-only")
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-wake", handle="wake",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    account_row = await store.get_account(ctx, account)
    item = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account_row.external_id,
        kind="conversations.mention", external_id=f"wake-{uuid4().hex[:8]}",
        external_user_id="wake-person", occurred_at=now, visibility=Visibility.PUBLIC,
        text="hello", handle="wake",
    )
    flows = _ResumeCounter()
    woke: list = []

    def wake(c, a) -> None:
        woke.append((str(c.tenant_id), str(a)))

    polling = Host(_Registry(_RepeatBatch((item,), "wake-poll")), store, flows, wake=wake)
    await polling.poll(ctx, account)
    assert flows.calls == 0
    assert woke[-1] == (str(ctx.tenant_id), str(account))
    await _work(ctx, polling, flows)
    assert flows.calls == 1

    hook = _Hook(item)
    webhooking = Host(hook, store, flows, wake=wake)
    before = len(woke)
    assert await webhooking.webhook(ctx, account, {}, b"{}") == 0
    assert hook.received == 1
    assert flows.calls == 1
    assert len(woke) == before + 1
    await _work(ctx, webhooking, flows)
    assert flows.calls == 2

    world = await _resume_org(ready, hold=False)
    world.desk._wake = lambda c: woke.append(("desk", str(c.tenant_id)))
    case = await _waiting_reply(ready, world, "wake-desk", "Wake wording.")
    world.channel.press(f"approve:{case['card']}")
    await world.desk.receive(world.ctx, {}, b"{}")
    assert world.sender.sent == []
    assert ("desk", str(world.ctx.tenant_id)) in woke
    await _work(world.ctx, world.host, world.flows)
    assert world.sender.sent == ["Wake wording."]
