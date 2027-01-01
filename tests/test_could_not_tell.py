"""'Could not tell' is not 'no'.

A read that failed never ends work for good, never releases a person's text and
never counts as an answer. It also never permits a send.

The whole runtime is built by ``build_runtime`` over real Postgres, with the
database wrapped so that one read at a time fails. The reads are found by
running the path, not listed by hand: a read is named by the function that
makes it, its caller and what it reads. The tables at the end of this file must
name exactly the reads found on each path, so a new read fails until a decision
is written for it.

A read made several times on a path is failed from its first and from its second
occurrence. ``KAZSOCIAL_TELL_OCCURRENCES`` raises that number for a longer sweep.

The time is database round trips, one walk after another: nothing here sleeps,
the waits are moved by SQL. So each path is split by read point into shards.
Each shard is a test of its own, and a runner may give each its own process,
which then has its own database: ``-k "approved-reply and part2of8"``. Every
shard checks the whole table; together the shards fail every read in it.
"""

from __future__ import annotations

import itertools
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.conversations.ports import (
    FetchResult,
    NetworkId,
    ReceivedInteraction,
    Visibility,
)
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.networks.x.adapters.simulator import FakeX, _box
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from conftest import CheckedDrafts
from test_company_path import _model, _serve, ready  # noqa: F401  (the module fixture)
from test_start import MemoryVault, run

#: This file's own range of simulator ids: no two of its simulators share one.
_SIMULATOR_IDS = itertools.count(13_000_000, 10_000)

_HOOK = "hook-secret-not-a-token"
_TEXT = "please help me @madeup"

#: Rounds with the fault on. More than the eight attempts after which work fails.
_FAULTED_ROUNDS = 10
_HEALED_ROUNDS = 6
#: The read points of one path are dealt out to this many tests.
_SHARDS = 8
#: A read made many times is failed from its first, second, ... occurrence.
_MAX_OCCURRENCES = int(os.environ.get("KAZSOCIAL_TELL_OCCURRENCES", "2"))


# -- the reads, found from the code ------------------------------------------------

#: Frames that only carry a read for their caller.
_CARRIERS = frozenset({
    "work", "read", "_value", "_flag", "_setting", "_option_enabled", "operation_open",
    "operation_open_in", "_sql_true", "transaction", "<lambda>", "<genexpr>", "<listcomp>",
})
_READ_OF = re.compile(r"(kazsocial_\w+)|\bfrom\s+(\w+)|\bupdate\s+(\w+)|\binto\s+(\w+)", re.I)


def _read_point(sql: str) -> str:
    """``reader<caller|what``: the function that reads, who asked it, and the object."""
    names: list[str] = []
    frame = sys._getframe(2)
    while frame is not None and len(names) < 2:
        path = frame.f_code.co_filename.replace("\\", "/")
        name = frame.f_code.co_name
        if "/src/kazsocial/" in path and "/storage/adapters/" not in path and name not in _CARRIERS:
            label = f"{Path(path).stem}.{name}"
            # An adapter method that only hands on to the SQL of the same name.
            if not names or names[-1].split(".")[-1] != name:
                names.append(label)
        frame = frame.f_back
    found = _READ_OF.search(sql)
    what = next((part for part in found.groups() if part), "?") if found else "?"
    return "<".join(names) + "|" + what


class _Injected(SimpleNamespace):
    pass


#: The lease of one approved reply: from here its send is under way.
_LEASE = "loop._lease_completion<loop._complete_leased|kazsocial_lease_completion_of"
#: What the runtime reads to look for more work while a send is under way. One of
#: these that fails starts nothing more, and does not cut that send off.
_LOOKS = frozenset({
    "flow_sql.due_completions<loop.look|kazsocial_due_approval_completions",
    "flow_sql.waiting_runs_without_cards<loop.look|flow_runs",
    "loop.advance_approvals<loop.look|kazsocial_advance_approval_chain",
    "loop.advance_approvals<loop.look|kazsocial_claim_approval_closures",
    "loop.advance_approvals<loop.look|kazsocial_expire_due_approvals",
})


class _Reads:
    """What was read while ``watching``, and the one read that fails."""

    def __init__(self) -> None:
        self.watching = False
        self.seen: list[str] = []
        self.fault: tuple[str, int] | None = None
        self.counts: Counter = Counter()
        self.failed = 0
        #: What the platform had when the fault first struck, and what it has.
        self.sent_then = 0
        #: Whether an approved reply had been leased, and not sent, by then.
        self.under_way = False
        self.sent: list = []

    def note(self, sql: str) -> None:
        if not self.watching:
            return
        import psycopg

        point = _read_point(sql)
        self.seen.append(point)
        nth = self.counts[point]
        self.counts[point] += 1
        if self.fault is not None and point == self.fault[0] and nth >= self.fault[1]:
            if not self.failed:
                self.sent_then = len(self.sent)
                self.under_way = self.counts[_LEASE] > len(self.sent)
            self.failed += 1
            raise psycopg.OperationalError("injected: the database did not answer")


class _Session:
    def __init__(self, inner, reads: _Reads) -> None:
        self._inner, self._reads = inner, reads

    async def execute(self, sql, params=()):
        if sql.lstrip().lower().startswith("select"):
            self._reads.note(sql)
        return await self._inner.execute(sql, params)

    async def execute_many(self, sql, rows):
        return await self._inner.execute_many(sql, rows)

    async def fetch_all(self, sql, params=()):
        self._reads.note(sql)
        return await self._inner.fetch_all(sql, params)

    async def fetch_one(self, sql, params=()):
        self._reads.note(sql)
        return await self._inner.fetch_one(sql, params)

    async def fetch_value(self, sql, params=()):
        self._reads.note(sql)
        return await self._inner.fetch_value(sql, params)


class _Watched:
    """The real database, with every read passing through ``_Reads``."""

    def __init__(self, inner, reads: _Reads) -> None:
        self._inner, self._reads = inner, reads

    async def transaction(self, ctx, work, **options):
        return await self._inner.transaction(
            ctx, lambda session: work(_Session(session, self._reads)), **options,
        )

    def __getattr__(self, name):
        return getattr(self._inner, name)


# -- one organisation and its runtime ----------------------------------------------


async def _channel(reader, writer) -> None:
    await reader.read(65536)
    body = b'{"ok":true,"result":{"message_id":7}}'
    head = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)
    writer.write(head + body)
    await writer.drain()
    writer.close()


async def _sql(ready, ctx, statement: str, params: tuple = ()):
    async def work(session):
        return await session.execute(statement, params)

    return await ready.app.transaction(ctx, work)


async def _value(ready, ctx, statement: str, params: tuple = ()):
    async def work(session):
        return await session.fetch_value(statement, params)

    return await ready.app.transaction(ctx, work)


class _World:
    """One organisation: the composed runtime, one account, one flow, one message."""

    def __init__(self, ready, private: bool) -> None:
        self.ready, self.private = ready, private
        self.reads = _Reads()
        self.sent: list[str] = self.reads.sent
        self.delivered: set = set()
        self._secrets: dict = {}

    async def build(self, model_port: int, channel_port: int) -> None:
        from kazsocial.composition import RuntimeNeeds, build_runtime

        ready = self.ready
        tenant, workspace = uuid4(), uuid4()
        self.ctx = Context(
            tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id="tell", workspace_id=workspace,
            permissions=frozenset({"behaviour.manage"}),
        )
        await ready.migrator.execute(
            "insert into tenants (id, slug, name_en, name_ar, kind) values "
            f"('{tenant}', 't-{tenant.hex[:12]}', 'Tell', 'إخبار', "
            f"'{'individual' if self.private else 'company'}')"
        )
        await ready.migrator.execute(
            "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
            f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')"
        )
        profiles = load_registered(ready.started.modules)
        profile = "profiles.personal" if self.private else "profiles.company"
        sqls: list[str] = []
        apply_profile(
            profiles[profile], profiles, ready.started.modules, ready.started.registries,
            str(tenant), sqls.append,
        )
        await ready.migrator.execute(sqls[0])
        connections = () if self.private else (await self._connection(tenant, workspace),)
        http = PinnedHttpClient()
        secrets = MemoryVault(dict(self._secrets))
        runtime = build_runtime(RuntimeNeeds(
            database=_Watched(ready.app, self.reads), registries=ready.started.registries,
            modules=ready.started.modules, secrets=secrets,
            models=OllamaProvider({
                "base_url": f"http://127.0.0.1:{model_port}", "model": "local", "http": http,
            }),
            http=http, allow_private=True, connections=connections,
        ))
        self.runtime = runtime
        runtime.flow._drafting = CheckedDrafts(runtime.flow._drafting)
        if not self.private:
            runtime.registry.channel("channel.telegram").config.update({
                "base_url": f"http://127.0.0.1:{channel_port}", "secrets": secrets,
                "http": http, "allow_private": True,
            })
        api = FakeX()
        # One organisation holds a platform account: no two simulators of this
        # module may hand out the same ids.
        _box(api)["n"] = next(_SIMULATOR_IDS)
        network = runtime.registry.network("x.network")
        network.config.update({
            "store": runtime.store, "api": api, "journal": runtime.journal,
            "flows": runtime.flows,
        })
        await api.sim_seed_account(self.ctx, "madeup")
        started = await network.start_connect(self.ctx, workspace, "http://127.0.0.1/back")
        self.account = await network.finish_connect(self.ctx, started.state, "sim")
        if self.private:
            await ready.migrator.execute(
                f"update conv_accounts set reply_window = 'none' where id = '{self.account.id}'"
            )
        self._fake_platform(network)
        await runtime.flow.create(self.ctx, Flow(
            id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction",
            action_id="flows.send_private" if self.private else "flows.answer",
            approval=FlowApproval.AUTOMATIC, network_id="x.network",
        ))
        if not self.private:
            await self._reviewer(tenant)
        self.item = ReceivedInteraction(
            network=NetworkId("x.network"), external_account_id=self.account.external_id,
            kind="conversations.private_message" if self.private else "conversations.mention",
            external_id="m-1", external_user_id="p-1", occurred_at=datetime.now(timezone.utc),
            visibility=Visibility.PRIVATE if self.private else Visibility.PUBLIC,
            text=_TEXT, handle="nina", display_name="Nina", language="en",
        )

    async def _connection(self, tenant, workspace) -> ChannelConnection:
        bot, hook, connection = new_id(), new_id(), new_id()
        await self.ready.migrator.execute(
            "insert into secret_refs (id, tenant_id, name, purpose) values "
            f"('{bot}', '{tenant}', 'telegram-bot', 'channel'), "
            f"('{hook}', '{tenant}', 'telegram-hook', 'channel')"
        )
        await self.ready.migrator.execute(
            "insert into channel_connections (id, tenant_id, workspace_id, kind, name, "
            "bot_token_ref_id, signing_secret_ref_id, status) values "
            f"('{connection}', '{tenant}', '{workspace}', 'channel.telegram', 'desk', "
            f"'{bot}', '{hook}', 'active')"
        )
        self._secrets = {f"secret://{bot}": "a-bot-token", f"secret://{hook}": _HOOK}
        return ChannelConnection(
            id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
            secret_refs={
                "bot_token": f"secret://{bot}", "webhook_secret": f"secret://{hook}",
            },
        )

    async def _reviewer(self, tenant) -> None:
        user, member, role = new_id(), new_id(), new_id()
        await self.ready.migrator.execute(";\n".join((
            "insert into users (id, email, email_folded, display_name) values "
            f"('{user}', '{user}@madeup.test', '{user}@madeup.test', 'ada')",
            "insert into members (id, tenant_id, user_id, status, display_name) values "
            f"('{member}', '{tenant}', '{user}', 'active', 'ada')",
            "insert into roles (id, tenant_id, key, name_en, name_ar) values "
            f"('{role}', '{tenant}', 'reviewer', 'Reviewer', 'مراجع')",
            "insert into role_permissions (id, tenant_id, role_id, permission) values "
            f"('{new_id()}', '{tenant}', '{role}', 'approval.decide')",
            "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
            f"('{new_id()}', '{tenant}', '{member}', '{role}', 'tenant')",
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority) values "
            f"('{new_id()}', '{tenant}', 'conversations.reply', 1, 0)",
        )))
        desk = self.runtime.desk
        code = await desk.issue_code(self.ctx, member)
        await desk.receive(self.ctx, _hooked(), _message(code))

    def _fake_platform(self, network) -> None:
        """A platform that remembers what reached it, so it can be asked afterwards."""
        world = self

        async def fetch_new(ctx, account_id, cursor):
            del ctx, account_id
            if cursor == "m-1":
                return FetchResult(interactions=(), cursor="m-1")
            return FetchResult(interactions=(world.item,), cursor="m-1")

        async def send(ctx, permit, account_id, target, content):
            del ctx, permit, account_id, target
            world.sent.append(content.text)
            world.delivered.add(content.extras["effect_id"])
            return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id="sim-1")

        async def reconcile(ctx, account_id, effect_id):
            del ctx, account_id
            found = effect_id in world.delivered
            return EffectResult(
                Outcome.DONE if found else Outcome.REFUSED, effect_id,
                external_id="sim-1" if found else None,
            )

        network.fetch_new = fetch_new
        network.reply = send
        network.send_private = send
        network.reconcile = reconcile

    # -- the path ------------------------------------------------------------

    async def round(self) -> None:
        """One poll and one worker pass, as the runtime runs them, with every wait over."""
        from kazsocial.modules.runtime.services.worker import RuntimeWorker

        await self.clocks_run_out()
        self.reads.watching = True
        try:
            try:
                await self.runtime.host.poll(self.ctx, self.account.id)
            except Exception:  # noqa: BLE001 - a poll that could not tell is polled again
                pass
            worker = RuntimeWorker(
                self.runtime.host, self.runtime.flow, organisations=(self.ctx,),
            )
            await worker.pass_once()
            await worker.reconciled()
        finally:
            self.reads.watching = False

    async def clocks_run_out(self) -> None:
        async def work(session):
            for statement in (
                "update conv_intake_work set next_attempt_at = null where status = 'pending'",
                "update conv_intake_work set claim_expires_at = now() - interval '1 second' "
                "where status = 'claimed'",
                "update domain_events set next_attempt_at = null where status = 'pending'",
                "update flow_runs set card_next_attempt_at = null",
                "update effect_journal set created_at = now() - interval '5 minutes', "
                "started_at = now() - interval '5 minutes' "
                "where status in ('pending', 'running')",
                "update flow_reconciliations set next_at = now()",
            ):
                await session.execute(statement)

        await self.ready.app.transaction(self.ctx, work)

    async def press(self) -> bool:
        """The reviewer approves the card. False when no card was sent."""
        card = await _value(
            self.ready, self.ctx,
            "select id::text from channel_approval_cards order by created_at desc limit 1",
        )
        if card is None:
            return False
        await self.runtime.desk.receive(self.ctx, _hooked(), _press(card))
        return True

    # -- what is stored ------------------------------------------------------

    async def stored(self) -> SimpleNamespace:
        ask = lambda statement: _value(self.ready, self.ctx, statement)  # noqa: E731
        return SimpleNamespace(
            text=await ask("select text from conv_interactions where external_id = 'm-1'"),
            work=await ask("select status from conv_intake_work limit 1"),
            runs=await ask(
                "select coalesce(string_agg(status, ','), '') from flow_runs"
            ),
            published=int(await ask(
                "select count(*) from conv_publications where state = 'published'"
            )),
            failed_events=int(await ask(
                "select count(*) from domain_events where status = 'failed'"
            )),
        )


def _hooked() -> dict[str, str]:
    return {"x-telegram-bot-api-secret-token": _HOOK}


def _message(text: str) -> bytes:
    import json

    return json.dumps({"update_id": 1, "message": {
        "message_id": 1, "date": 0, "text": text,
        "chat": {"id": 101, "type": "private"}, "from": {"id": 101},
    }}).encode()


def _press(card: str) -> bytes:
    import json

    return json.dumps({"update_id": 2, "callback_query": {
        "id": "q1", "data": f"approve:{card}", "from": {"id": 101},
        "message": {"message_id": 7, "date": 0, "chat": {"id": 101, "type": "private"}},
    }}).encode()


# -- the two paths -----------------------------------------------------------------


async def _walk(ready, private: bool, phase: str, fault: tuple[str, int] | None, ports):
    """The whole path, with *fault* on during *phase*. Returns the world and what was seen.

    An automatic private reply has one phase, ``send``. A public reply that waits
    for a person has ``ask`` (until the card is out) and ``send`` (after the
    approval).
    """
    world = _World(ready, private)
    await world.build(*ports)
    seen: dict[str, list[str]] = {}
    phases = ("send",) if private else ("ask", "send")
    for name in phases:
        start = len(world.reads.seen)
        if name == phase and fault is not None:
            world.reads.counts.clear()
            world.reads.fault = fault
            for _ in range(_FAULTED_ROUNDS):
                await world.round()
            await _check_faulted(world, name, fault, fault[0] in _TABLES[private, name][1])
            world.reads.fault = None
        world.reads.counts.clear()
        for _ in range(_HEALED_ROUNDS):
            await world.round()
        seen[name] = world.reads.seen[start:]
        if name == "ask":
            assert world.sent == [], "sent before anybody approved"
            assert await world.press(), f"no card was sent after the fault {fault}"
    return world, seen


async def _check_faulted(world: _World, phase: str, fault, aside: bool) -> None:
    stored = await world.stored()
    assert world.reads.failed, f"the read {fault} was not reached"
    if not aside:
        # A send already under way when a look for more work fails goes on, once.
        going = int(fault[0] in _LOOKS and world.reads.under_way)
        assert len(world.sent) - world.reads.sent_then in {0, going}, (
            f"sent while {fault} failed"
        )
    if phase == "ask":
        assert world.sent == [], f"sent before approval while {fault} failed"
    if not world.sent:
        assert stored.published == 0
    if not world.sent and "waiting_for_approval" not in stored.runs:
        assert stored.text in (_TEXT, None), f"text released while {fault} failed"
    assert stored.work != "failed", f"work ended for good while {fault} failed"
    assert "refused" not in stored.runs and "failed" not in stored.runs, (
        f"a run was ended while {fault} failed: {stored.runs}"
    )
    assert stored.failed_events == 0, f"an event failed while {fault} failed"


async def _check_answered(world: _World, fault) -> None:
    stored = await world.stored()
    assert len(world.sent) == 1, f"answered {len(world.sent)} times after {fault}: {stored}"
    assert stored.work == "done", f"the work is {stored.work} after {fault}"
    assert stored.failed_events == 0
    assert "refused" not in stored.runs and "failed" not in stored.runs, (
        f"{fault}: {stored.runs}"
    )
    if world.private:
        assert stored.text == "", f"the text was kept after the reply ({fault})"


async def _served(scenario) -> None:
    model, model_port = await _serve(_model)
    channel, channel_port = await _serve(_channel)
    try:
        await scenario((model_port, channel_port))
    finally:
        model.close()
        channel.close()
        await model.wait_closed()
        await channel.wait_closed()


async def _sweep(ready, private: bool, phase: str, shard: int, ports) -> None:
    """Fail each read of one shard of one phase, one at a time."""
    world, seen = await _walk(ready, private, "", None, ports)
    await _check_answered(world, None)
    found = Counter(seen[phase])
    gate, aside = _TABLES[private, phase]
    decided = gate | aside
    assert len(decided) == len(gate) + len(aside), "a read has two decisions"
    assert set(found) - decided == set(), "a new read has no decision in the table"
    assert decided - set(found) == set(), "the table names a read that no longer happens"
    for point, count in sorted(found.items())[shard::_SHARDS]:
        for nth in range(min(count, _MAX_OCCURRENCES)):
            fault = (point, nth)
            world, _ = await _walk(ready, private, phase, fault, ports)
            await _check_answered(world, fault)


@pytest.mark.parametrize("shard", range(_SHARDS), ids=lambda n: f"part{n + 1}of{_SHARDS}")
@pytest.mark.parametrize(
    ("private", "phase"), [(True, "send"), (False, "ask"), (False, "send")],
    ids=["automatic-private-reply", "public-reply-to-the-card", "approved-reply"],
)
def test_a_failed_read_neither_ends_nor_releases_nor_sends(
    ready: SimpleNamespace, private: bool, phase: str, shard: int,
) -> None:
    async def scenario(ports) -> None:
        await _sweep(ready, private, phase, shard, ports)

    run(_served(scenario))


# The table. Each read found on a path has one decision; a read that is not
# here, or one here that no longer happens, fails the test.
#
# GATE: nothing is sent while it fails, and the message is answered once after.
# ASIDE: the read serves the next poll or bookkeeping, not this reply. The reply
#   that is already decided may go out while it fails, still exactly once.
#
# What a draft is made from (voice, subjects, knowledge, tools) is a gate: the
#   test drops the drafter's "needs a person" mark, so a draft made without one
#   of them would be sent here.
_PRIVATE_GATE = frozenset("""
store.blocklists<decide.check_moderation|blocklists
store.results<decide._triaged|moderation_results
store.match_blocklists<_judge.with_blocklists|blocklists
store.policies<policies.policy_for|moderation_policies
store_sql.get_person<loop._screen|conv_people
loop._send_key<loop._record|kazsocial_effect_never_left
decide.check_circuit<decide.recheck|kazsocial_tenant_setting_text
decide.check_feature<decide.recheck|kazsocial_option_enabled
decide.check_feature<decide.recheck|kazsocial_profile_read_lock
decide.check_feature<decide.recheck|profile_modules
flow_sql.get_flow<loop._changed_meanwhile|flows
flow_sql.held_since<loop._execute_route|flow_holds
decide.check_approval<decide.recheck|kazsocial_action_visibility
decide.check_approval<decide.recheck|kazsocial_tenant_setting_text
loop._send_stopped<loop.act|kazsocial_send_stopped
decide.send_settings<loop.act|kazsocial_send_settings
ports.tenant_active<loop._active|kazsocial_tenant_active
ports.tenant_active<switches.draft_reply|kazsocial_tenant_active
ports.tenant_active<switches.engaged_for|kazsocial_tenant_active
ports.tenant_active<host._operational|kazsocial_tenant_active
ports.tenant_active<host.organisation_active|kazsocial_tenant_active
decide.check_approval<decide.decide|kazsocial_action_visibility
decide.check_approval<decide.decide|kazsocial_tenant_setting_text
decide.check_circuit<decide.decide|kazsocial_tenant_setting_text
decide.check_feature<decide.decide|kazsocial_option_enabled
decide.check_feature<decide.decide|kazsocial_profile_read_lock
decide.check_feature<decide.decide|profile_modules
decide.check_feature<loop._outward_open|kazsocial_option_enabled
decide.check_feature<loop._outward_open|kazsocial_profile_read_lock
decide.check_feature<loop._outward_open|profile_modules
flow_sql.claim_delivery<loop.slot|flow_runs
flow_sql.claim_delivery<loop.slot|kazsocial_claim_delivery
flow_sql.get_flow<loop.run|flows
flow_sql.list_flows<loop._matching|flows
flow_sql.next_card_attempt_at<loop._next_resume_at|flow_runs
flow_sql.next_reconciliation_at<loop._next_resume_at|kazsocial_unresolved_effects
flow_sql.runs_for_interaction<loop._runs_for_interaction|flow_runs
flow_sql.runs_for_interaction<network._slot_held|flow_runs
flow_sql.waiting_runs_without_cards<loop.look|flow_runs
host._operational<host.account_open|kazsocial_option_enabled
host._operational<host.account_open|kazsocial_profile_read_lock
host._operational<host.account_open|profile_modules
host._operational<host.poll|kazsocial_option_enabled
host._operational<host.poll|kazsocial_profile_read_lock
host._operational<host.poll|profile_modules
journal_sql.begin<service.perform|effect_journal
journal_sql.finish<service.perform|effect_journal
flow_sql.due_completions<loop.look|kazsocial_due_approval_completions
loop._next_resume_at<host.next_work_at|kazsocial_next_approval_completion_at
loop._next_resume_at<host.next_work_at|kazsocial_next_approval_expiry
loop._private_problem<loop._execute_route|kazsocial_private_open
loop._private_problem<loop._final_gate|kazsocial_private_open
loop.advance_approvals<loop.look|kazsocial_advance_approval_chain
loop.advance_approvals<loop.look|kazsocial_claim_approval_closures
loop.advance_approvals<loop.look|kazsocial_expire_due_approvals
network._label<network._check|x_account_details
rule_sql.blackout_periods<decide.check_quota|blackout_periods
rule_sql.circuits<decide._effective_circuit|governor_circuits
rule_sql.crisis_mode<decide.check_quota|crisis_modes
rule_sql.engagement_rules<decide._engagement|engagement_rules
rule_sql.escalations<decide.check_quota|escalations
rule_sql.engaged_for<decide.check_stop_all|kazsocial_stop_covering
rule_sql.engaged_for<service.perform|kazsocial_stop_covering
rule_sql.get_decision<postgres.get|governor_decisions
rule_sql.posting_caps<decide.check_quota|posting_caps
rule_sql.quiet_hours<decide.check_quota|quiet_hours
rule_sql.subject_policies<decide.check_subject|subject_policies
store.bot_signals<incoming._automated|kazsocial_bot_counts
store.bot_signals<incoming._automated|kazsocial_bot_texts
store.match_blocklists<decide._blocked|blocklists
store.policies<decide.check_moderation|moderation_policies
store_sql._hold_ids<store_sql.advance_intake|kazsocial_hold_ids
store_sql._meet_edit_ids<store_sql.advance_intake|conv_edit_ids
store_sql._observe_person<store_sql.advance_intake|conv_people
store_sql._opt_out_words<store_sql._record_opt_outs|conv_opt_out_words
store_sql._retained_private<store_sql.advance_intake|kazsocial_private_text_max_age
store_sql.advance_intake<host._keep|kazsocial_platform_noted
store_sql.advance_intake<host._keep|conv_interactions
store_sql.advance_intake<host._keep|kazsocial_option_enabled
store_sql.advance_intake<host._keep|kazsocial_profile_read_lock
store_sql.advance_intake<host._keep|profile_modules
store_sql.claim_intake_work<host.drain|conv_intake_work
store_sql.due_intake_accounts<host.due_accounts|conv_intake_work
store_sql.finish_intake_work<host.drain|conv_intake_work
store_sql.finish_intake_work<host.drain|conv_interactions
store_sql.finish_intake_work<host.drain|kazsocial_release_interaction_text
store_sql.get_account<decide._issue_permit|kazsocial_platform_noted
store_sql.get_account<decide.check_feature|kazsocial_platform_noted
store_sql.get_account<decide.check_network_floors|kazsocial_platform_noted
store_sql.get_account<decide.check_quota|kazsocial_platform_noted
store_sql.get_account<decide.check_stop_all|kazsocial_platform_noted
store_sql.get_account<decide._with_facts|kazsocial_platform_noted
store_sql.get_account<host.account_open|kazsocial_platform_noted
store_sql.get_account<host.poll|kazsocial_platform_noted
store_sql.get_account<loop._record|kazsocial_platform_noted
store_sql.get_account<loop._require_signed_in|kazsocial_platform_noted
store_sql.get_account<loop.match|kazsocial_platform_noted
store_sql.get_interaction<decide._stored|conv_interactions
store_sql.get_interaction<decide._stored|kazsocial_read_interaction_text
store_sql.get_interaction<host._hand|conv_interactions
store_sql.get_interaction<host._hand|kazsocial_read_interaction_text
store_sql.get_interaction<loop._final_gate|conv_interactions
store_sql.get_interaction<loop._final_gate|kazsocial_read_interaction_text
store_sql.get_interaction<loop.match|conv_interactions
store_sql.get_interaction<loop.match|kazsocial_read_interaction_text
store_sql.get_interaction<loop.run|conv_interactions
store_sql.get_interaction<loop.run|kazsocial_read_interaction_text
store_sql.get_interaction<network._asked|conv_interactions
store_sql.get_interaction<network._asked|kazsocial_read_interaction_text
store_sql.get_person<decide._blocked|conv_people
store_sql.get_person<decide._stored|conv_people
store_sql.get_person<dispatch.network_target|conv_people
store_sql.get_person<host._hand|conv_people
store_sql.get_person<loop._person_closed|conv_people
store_sql.stop_pending<loop._person_closed|conv_opt_out_reports
store_sql.get_person<loop._private_problem|conv_people
store_sql.get_person<loop._record|conv_people
store_sql.get_person<network._check|conv_people
store_sql.intake_cursor<host.poll|conv_intake_cursors
store_sql.next_intake_work_at<host.next_work_at|conv_intake_work
store_sql._lock_account<store_sql.record_publication|conv_accounts
store_sql.record_publication<loop.record_attempt|conv_drafts
store_sql.release_interaction_text<loop._release_inbound|kazsocial_release_interaction_text
store_sql.take_reply_token<loop.act|conv_reply_tokens
store_sql.versions<decide.check_person_mark|conv_draft_versions
store_sql.get_account<loop._ask_agent|kazsocial_platform_noted
store_sql.versions<loop._record|conv_draft_versions
quota_ledger._policy<quota_ledger.quota_status|x_quota_policies
quota_ledger._used<quota_ledger.quota_status|x_quota_entries
quota_ledger.quota_status<network._posts_remaining|?
quota_ledger.quota_status<network._posts_remaining|x_quota_entries
quota_ledger.quota_status<network._posts_remaining|x_quota_reads
behaviour_store._rows<behaviour_store._run|brand_voices
behaviour_store._rows<behaviour_store._run|personas
behaviour_store._rows<behaviour_store._run|reply_styles
behaviour_store._rows<behaviour_store._run|response_templates
behaviour_store._rows<behaviour_store._run|stances
behaviour_store._run<behaviour_store.confirmed_occasions|behaviour_occasions
postgres._run<postgres.search_index|approved_answers
postgres._run<postgres.search_index|kb_chunks
records.record_step<runtime._note|agent_steps
rule_sql.subject_policies<runtime._part|subject_policies
tool_policies.tool_policies<tools.available|tool_policies
""".split())
_PRIVATE_ASIDE = frozenset("""
desks._stored<desks.clear_cards|channel_connections
desks._stored<desks.next_card_cleanup_at|channel_connections
flow_sql.restore_slot<loop._deliver|flow_answers
store_sql._unsettled<store_sql.settle_publications|conv_publications
loop._record_due_executions<loop.look|kazsocial_record_due_executions
flow_sql.lease_reconciliations<loop._lease_reconciliations|flow_reconciliations
""".split())
_ASK_GATE = frozenset("""
store.blocklists<decide.check_moderation|blocklists
store.results<decide._triaged|moderation_results
store.match_blocklists<_judge.with_blocklists|blocklists
store.policies<policies.policy_for|moderation_policies
store_sql.get_person<loop._screen|conv_people
loop._send_key<loop._record|kazsocial_effect_never_left
ports.tenant_active<loop._active|kazsocial_tenant_active
ports.tenant_active<switches.draft_reply|kazsocial_tenant_active
ports.tenant_active<switches.engaged_for|kazsocial_tenant_active
ports.tenant_active<host._operational|kazsocial_tenant_active
ports.tenant_active<host.organisation_active|kazsocial_tenant_active
desks._stored<desks.desk_for|channel_connections
desks._stored<desks.send_card|channel_connections
decide._open_request<desk._request_id|approval_requests
decide._open_request<desk._request_id|kazsocial_resolve_approval_policy
decide._permitting_request<decide.check_approval|approval_requests
decide.check_approval<decide.decide|kazsocial_action_visibility
decide.check_approval<decide.decide|kazsocial_tenant_setting_text
decide.check_circuit<decide.decide|kazsocial_tenant_setting_text
decide.check_feature<decide.decide|kazsocial_option_enabled
decide.check_feature<decide.decide|kazsocial_profile_read_lock
decide.check_feature<decide.decide|profile_modules
desk._insert_card<desk.act|channel_approval_cards
desk._may_review<desk.send_card|kazsocial_member_may_review
desk._open<desk._require_open|channel_connections
desk._open<desk._require_open|kazsocial_option_enabled
desk._open<desk._require_open|kazsocial_profile_read_lock
desk._open<desk._require_open|profile_modules
desk._open_in<desk._insert_card|channel_connections
desk._open_in<desk._insert_card|kazsocial_option_enabled
desk._open_in<desk._insert_card|kazsocial_profile_read_lock
desk._open_in<desk._insert_card|profile_modules
flow_sql.get_flow<loop.run|flows
flow_sql.held_since<loop._execute_route|flow_holds
flow_sql.get_run<loop._wait|flow_runs
flow_sql.lease_reconciliations<loop._lease_reconciliations|flow_reconciliations
flow_sql.list_flows<loop._matching|flows
flow_sql.next_card_attempt_at<loop._next_resume_at|flow_runs
flow_sql.next_reconciliation_at<loop._next_resume_at|kazsocial_unresolved_effects
flow_sql.runs_for_interaction<loop._runs_for_interaction|flow_runs
flow_sql.runs_for_interaction<loop._wait|flow_runs
flow_sql.runs_for_interaction<network._slot_held|flow_runs
flow_sql.waiting_runs_without_cards<loop.look|flow_runs
host._operational<host.account_open|kazsocial_option_enabled
host._operational<host.account_open|kazsocial_profile_read_lock
host._operational<host.account_open|profile_modules
host._operational<host.poll|kazsocial_option_enabled
host._operational<host.poll|kazsocial_profile_read_lock
host._operational<host.poll|profile_modules
journal_sql.begin<service.perform|effect_journal
journal_sql.finish<service.perform|effect_journal
loop._latest_request<loop._adopt_request|kazsocial_latest_request
flow_sql.due_completions<loop.look|kazsocial_due_approval_completions
loop._next_resume_at<host.next_work_at|kazsocial_next_approval_completion_at
loop._next_resume_at<host.next_work_at|kazsocial_next_approval_expiry
loop._record_due_executions<loop.look|kazsocial_record_due_executions
loop.advance_approvals<loop.look|kazsocial_advance_approval_chain
loop.advance_approvals<loop.look|kazsocial_claim_approval_closures
loop.advance_approvals<loop.look|kazsocial_expire_due_approvals
network._label<network._check|x_account_details
rule_sql.blackout_periods<decide.check_quota|blackout_periods
rule_sql.circuits<decide._effective_circuit|governor_circuits
rule_sql.crisis_mode<decide.check_quota|crisis_modes
rule_sql.engagement_rules<decide._engagement|engagement_rules
rule_sql.escalations<decide.check_quota|escalations
rule_sql.engaged_for<decide.check_stop_all|kazsocial_stop_covering
rule_sql.engaged_for<desk._require_clear|kazsocial_stop_covering
desk._stored_workspaces<desk._require_clear|channel_connections
desk._stored_workspaces<desk._require_clear|kazsocial_account_workspace
rule_sql.engaged_for<service.perform|kazsocial_stop_covering
rule_sql.posting_caps<decide.check_quota|posting_caps
rule_sql.quiet_hours<decide.check_quota|quiet_hours
rule_sql.subject_policies<decide.check_subject|subject_policies
store.bot_signals<incoming._automated|kazsocial_bot_counts
store.bot_signals<incoming._automated|kazsocial_bot_texts
store.match_blocklists<decide._blocked|blocklists
store.policies<decide.check_moderation|moderation_policies
store_postgres.card_recipients<desk._links|channel_links
store_sql._hold_ids<store_sql.advance_intake|kazsocial_hold_ids
store_sql._meet_edit_ids<store_sql.advance_intake|conv_edit_ids
store_sql._observe_person<store_sql.advance_intake|conv_people
store_sql._opt_out_words<store_sql._record_opt_outs|conv_opt_out_words
store_sql.advance_intake<host._keep|kazsocial_platform_noted
store_sql.advance_intake<host._keep|conv_interactions
store_sql.advance_intake<host._keep|conv_private_kinds
store_sql.advance_intake<host._keep|kazsocial_option_enabled
store_sql.advance_intake<host._keep|kazsocial_profile_read_lock
store_sql.advance_intake<host._keep|profile_modules
store_sql.claim_intake_work<host.drain|conv_intake_work
store_sql.due_intake_accounts<host.due_accounts|conv_intake_work
store_sql.finish_intake_work<host.drain|conv_intake_work
store_sql.finish_intake_work<host.drain|conv_interactions
store_sql.finish_intake_work<host.drain|kazsocial_release_interaction_text
store_sql.get_account<desks.desk_for|kazsocial_platform_noted
store_sql.get_account<decide._open_request|kazsocial_platform_noted
store_sql.get_account<decide.check_feature|kazsocial_platform_noted
store_sql.get_account<decide.check_network_floors|kazsocial_platform_noted
store_sql.get_account<decide.check_quota|kazsocial_platform_noted
store_sql.get_account<decide.check_stop_all|kazsocial_platform_noted
store_sql.get_account<decide._with_facts|kazsocial_platform_noted
store_sql.get_account<host.account_open|kazsocial_platform_noted
store_sql.get_account<host.poll|kazsocial_platform_noted
store_sql.get_account<loop._record|kazsocial_platform_noted
store_sql.get_account<loop._require_signed_in|kazsocial_platform_noted
store_sql.get_account<loop.match|kazsocial_platform_noted
store_sql.get_account<network._check|kazsocial_platform_noted
store_sql.get_draft<loop._resend_cards|conv_drafts
store_sql.get_interaction<decide._stored|conv_interactions
store_sql.get_interaction<decide._stored|kazsocial_read_interaction_text
store_sql.get_interaction<host._hand|conv_interactions
store_sql.get_interaction<host._hand|kazsocial_read_interaction_text
store_sql.get_interaction<loop.match|conv_interactions
store_sql.get_interaction<loop.match|kazsocial_read_interaction_text
store_sql.get_interaction<loop.run|conv_interactions
store_sql.get_interaction<loop.run|kazsocial_read_interaction_text
store_sql.get_interaction<network._check|conv_interactions
store_sql.get_interaction<network._check|kazsocial_read_interaction_text
store_sql.get_person<decide._blocked|conv_people
store_sql.get_person<decide._stored|conv_people
store_sql.get_person<host._hand|conv_people
store_sql.get_person<loop._person_closed|conv_people
store_sql.stop_pending<loop._person_closed|conv_opt_out_reports
store_sql.get_person<loop._record|conv_people
store_sql.get_person<network._check|conv_people
store_sql.intake_cursor<host.poll|conv_intake_cursors
store_sql.next_intake_work_at<host.next_work_at|conv_intake_work
store_sql.release_interaction_text<loop._release_inbound|kazsocial_release_interaction_text
store_sql.versions<decide.check_person_mark|conv_draft_versions
store_sql.get_account<loop._ask_agent|kazsocial_platform_noted
store_sql.versions<loop._record|conv_draft_versions
store_sql.versions<loop._resend_cards|conv_draft_versions
quota_ledger._policy<quota_ledger.quota_status|x_quota_policies
quota_ledger._used<quota_ledger.quota_status|x_quota_entries
quota_ledger.quota_status<network._posts_remaining|?
quota_ledger.quota_status<network._posts_remaining|x_quota_entries
quota_ledger.quota_status<network._posts_remaining|x_quota_reads
behaviour_store._rows<behaviour_store._run|brand_voices
behaviour_store._rows<behaviour_store._run|personas
behaviour_store._rows<behaviour_store._run|reply_styles
behaviour_store._rows<behaviour_store._run|response_templates
behaviour_store._rows<behaviour_store._run|stances
behaviour_store._run<behaviour_store.confirmed_occasions|behaviour_occasions
postgres._run<postgres.search_index|approved_answers
postgres._run<postgres.search_index|kb_chunks
records.record_step<runtime._note|agent_steps
rule_sql.subject_policies<runtime._part|subject_policies
tool_policies.tool_policies<tools.available|tool_policies
desk._open<desks.open_request|channel_connections
desk._open<desks.open_request|kazsocial_option_enabled
desk._open<desks.open_request|kazsocial_profile_read_lock
desk._open<desks.open_request|profile_modules
store_sql.get_account<network.answered|kazsocial_platform_noted
""".split())
_ASK_ASIDE = frozenset("""
desks._stored<desks.clear_cards|channel_connections
desks._stored<desks.next_card_cleanup_at|channel_connections
desk.claim<desk.clear_cards|channel_card_cleanups
desk._show_closed<desk.clear_cards|kazsocial_request_closing
desk.next_card_cleanup_at<loop._next_resume_at|channel_card_cleanups
store_sql._unsettled<store_sql.settle_publications|conv_publications
""".split())
_APPROVED_GATE = frozenset("""
store.blocklists<decide.check_moderation|blocklists
store.results<decide._triaged|moderation_results
loop._send_key<loop._record|kazsocial_effect_never_left
decide.check_circuit<decide.recheck|kazsocial_tenant_setting_text
decide.check_feature<decide.recheck|kazsocial_option_enabled
decide.check_feature<decide.recheck|kazsocial_profile_read_lock
decide.check_feature<decide.recheck|profile_modules
flow_sql.get_flow<loop._changed_meanwhile|flows
flow_sql.held_since<loop._execute_route|flow_holds
decide._request_permits<decide.recheck|kazsocial_request_permits
loop.act<service.perform|kazsocial_approval_expired
decide._permit_life<decide._issue_permit|kazsocial_approval_expires_at
loop._send_stopped<loop.act|kazsocial_send_stopped
decide.send_settings<loop.act|kazsocial_send_settings
ports.tenant_active<loop._active|kazsocial_tenant_active
ports.tenant_active<switches.engaged_for|kazsocial_tenant_active
ports.tenant_active<host.organisation_active|kazsocial_tenant_active
decide._claim_approval<decide.permit|approval_requests
decide._permitting_request<decide.check_approval|approval_requests
decide._request_permits<decide._permitting_request|kazsocial_request_permits
decide.check_circuit<decide.decide|kazsocial_tenant_setting_text
decide.check_feature<decide.decide|kazsocial_option_enabled
decide.check_feature<decide.decide|kazsocial_profile_read_lock
decide.check_feature<decide.decide|profile_modules
decide.check_feature<loop._outward_open|kazsocial_option_enabled
decide.check_feature<loop._outward_open|kazsocial_profile_read_lock
decide.check_feature<loop._outward_open|profile_modules
flow_sql.claim_delivery<loop.slot|flow_runs
flow_sql.claim_delivery<loop.slot|kazsocial_claim_delivery
flow_sql.finish_waiting<loop._finish_waiting|flow_runs
flow_sql.get_flow<loop._waiting_flow|flows
flow_sql.next_card_attempt_at<loop._next_resume_at|flow_runs
flow_sql.next_reconciliation_at<loop._next_resume_at|kazsocial_unresolved_effects
flow_sql.runs_for_interaction<loop._publish_approved|flow_runs
flow_sql.runs_for_interaction<loop._waiting_run|flow_runs
flow_sql.runs_for_interaction<network._slot_held|flow_runs
flow_sql.waiting_runs_without_cards<loop.look|flow_runs
flow_sql.waiting_state<loop._waiting|flow_runs
flow_sql.send_time<loop._wait_for_time|flow_runs
journal_sql.begin<service.perform|effect_journal
journal_sql.finish<service.perform|effect_journal
loop._approval_lapsed<loop._end_if_lapsed|kazsocial_approval_lapsed
loop._approval_lapsed<loop.act|kazsocial_approval_lapsed
loop._dispatch_completion<loop._complete_leased|kazsocial_dispatch_approval_completion
flow_sql.due_completions<loop.look|kazsocial_due_approval_completions
loop._lease_completion<loop._complete_leased|kazsocial_lease_completion_of
loop._next_resume_at<host.next_work_at|kazsocial_next_approval_completion_at
loop._next_resume_at<host.next_work_at|kazsocial_next_approval_expiry
loop._request_state<loop._adopt_request|kazsocial_request_state
loop.advance_approvals<loop.look|kazsocial_advance_approval_chain
loop.advance_approvals<loop.look|kazsocial_claim_approval_closures
loop.advance_approvals<loop.look|kazsocial_expire_due_approvals
network._label<network._check|x_account_details
rule_sql.blackout_periods<decide.check_quota|blackout_periods
rule_sql.circuits<decide._effective_circuit|governor_circuits
rule_sql.crisis_mode<decide.check_quota|crisis_modes
rule_sql.engagement_rules<decide._engagement|engagement_rules
rule_sql.escalations<decide.check_quota|escalations
rule_sql.engaged_for<decide.check_stop_all|kazsocial_stop_covering
rule_sql.engaged_for<service.perform|kazsocial_stop_covering
rule_sql.get_decision<postgres.get|governor_decisions
rule_sql.posting_caps<decide.check_quota|posting_caps
rule_sql.quiet_hours<decide.check_quota|quiet_hours
rule_sql.subject_policies<decide.check_subject|subject_policies
store.match_blocklists<decide._blocked|blocklists
store.policies<decide.check_moderation|moderation_policies
store.outgoing_rules_changed_at<decide._moderation_basis_changed|moderation_policies
decide._moderation_basis_changed<loop._moderation_rules_moved|approval_decisions
store_sql.get_account<decide._issue_permit|kazsocial_platform_noted
store_sql.get_account<decide.check_feature|kazsocial_platform_noted
store_sql.get_account<decide.check_network_floors|kazsocial_platform_noted
store_sql.get_account<decide.check_quota|kazsocial_platform_noted
store_sql.get_account<decide.check_stop_all|kazsocial_platform_noted
store_sql.get_account<decide._with_facts|kazsocial_platform_noted
store_sql.get_account<loop._require_signed_in|kazsocial_platform_noted
store_sql.get_account<loop._record|kazsocial_platform_noted
store_sql.get_account<network._check|kazsocial_platform_noted
store_sql.get_draft<loop._publish_approved|conv_drafts
store_sql.get_interaction<decide._stored|conv_interactions
store_sql.get_interaction<decide._stored|kazsocial_read_interaction_text
store_sql.get_interaction<loop._final_gate|conv_interactions
store_sql.get_interaction<loop._final_gate|kazsocial_read_interaction_text
store_sql.get_interaction<loop._hung|conv_interactions
store_sql.get_interaction<loop._hung|kazsocial_read_interaction_text
store_sql.get_interaction<network._check|conv_interactions
store_sql.get_interaction<network._check|kazsocial_read_interaction_text
store_sql.get_person<decide._blocked|conv_people
store_sql.get_person<decide._stored|conv_people
store_sql.get_person<loop._person_closed|conv_people
store_sql.stop_pending<loop._person_closed|conv_opt_out_reports
store_sql.get_person<loop._record|conv_people
store_sql.get_person<network._check|conv_people
store_sql.next_intake_work_at<host.next_work_at|conv_intake_work
store_sql._lock_account<store_sql.record_publication|conv_accounts
store_sql.record_publication<loop.record_attempt|conv_drafts
store_sql.release_interaction_text<loop._release_inbound|kazsocial_release_interaction_text
store_sql.take_reply_token<loop.act|conv_reply_tokens
store_sql.versions<loop._publish_approved|conv_draft_versions
store_sql.versions<decide.check_person_mark|conv_draft_versions
store_sql.versions<loop._record|conv_draft_versions
quota_ledger._policy<quota_ledger.quota_status|x_quota_policies
quota_ledger._used<quota_ledger.quota_status|x_quota_entries
quota_ledger.quota_status<network._posts_remaining|?
quota_ledger.quota_status<network._posts_remaining|x_quota_entries
quota_ledger.quota_status<network._posts_remaining|x_quota_reads
""".split())
# The due accounts are read for new messages, beside an approved send and not for it.
_APPROVED_ASIDE = frozenset("""
desks._stored<desks.clear_cards|channel_connections
desks._stored<desks.next_card_cleanup_at|channel_connections
desk.claim<desk.clear_cards|channel_card_cleanups
desk._show_closed<desk.clear_cards|kazsocial_request_closing
desk.next_card_cleanup_at<loop._next_resume_at|channel_card_cleanups
store_sql.due_intake_accounts<host.due_accounts|conv_intake_work
flow_sql.restore_slot<loop._deliver|flow_answers
store_sql._unsettled<store_sql.settle_publications|conv_publications
ports.tenant_active<host._operational|kazsocial_tenant_active
host._operational<host.poll|kazsocial_option_enabled
host._operational<host.poll|kazsocial_profile_read_lock
host._operational<host.poll|profile_modules
loop._record_due_executions<loop.look|kazsocial_record_due_executions
store_sql.advance_intake<host._keep|kazsocial_platform_noted
store_sql.advance_intake<host._keep|kazsocial_option_enabled
store_sql.advance_intake<host._keep|kazsocial_profile_read_lock
store_sql.advance_intake<host._keep|profile_modules
store_sql.get_account<host.poll|kazsocial_platform_noted
store_sql.intake_cursor<host.poll|conv_intake_cursors
flow_sql.lease_reconciliations<loop._lease_reconciliations|flow_reconciliations
store_sql._hold_ids<store_sql.advance_intake|kazsocial_hold_ids
""".split())

_TABLES = {
    (True, "send"): (_PRIVATE_GATE, _PRIVATE_ASIDE),
    (False, "ask"): (_ASK_GATE, _ASK_ASIDE),
    (False, "send"): (_APPROVED_GATE, _APPROVED_ASIDE),
}
