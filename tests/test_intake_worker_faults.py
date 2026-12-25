"""Intake and worker faults: a passing fault never erases, drops or starves work.

Each test states a failure a review reproduced. The database tests use the
real schema and real row-level security; the worker tests use a fake host and
count tasks and units, never elapsed time.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    NetworkId,
    NetworkPerson,
    NetworkPersonId,
    ReceivedInteraction,
    Visibility,
)
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.effects.ports import EffectStatus
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.runtime.services import host as host_module
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.worker import RuntimeWorker
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from test_runtime_repair import (  # noqa: F401
    _APP_REF, _REF, _Flows, _Poll, _Registry, _delivery_world, ready, run,
)
from test_runtime_worker import _Journal, _Leased, _NoSwitch, _OpenProfile, _SendingFlows, _turns


# -- the database world -----------------------------------------------------------


#: The platform id of the latest organisation's account. One organisation holds
#: a platform account, and the tests of this module share a database.
_ACCOUNT = "acct-1"


async def _org(ready: SimpleNamespace, database=None):
    """A new organisation with the personal profile and one connected account."""
    global _ACCOUNT
    tenant, workspace = uuid4(), uuid4()
    _ACCOUNT = f"acct-{tenant.hex[-12:]}"
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'f-{tenant.hex[:12]}', 'Faults', 'أعطال', 'individual')"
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
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="faults", workspace_id=workspace,
    )
    store = PostgresConversationStore(
        {"database": database or ready.app}, registries=ready.started.registries,
    )
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=workspace,
        network=NetworkId("x.network"), external_id=_ACCOUNT, handle="madeup",
        status=AccountStatus.CONNECTED,
        # Long ago: a time a test makes up is still after the account was connected.
        connected_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
    ))
    return ctx, store, account


def _item(external_id, text="a made-up private question", *, private=True, **changes):
    values = dict(
        network=NetworkId("x.network"), external_account_id=_ACCOUNT,
        kind="conversations.private_message" if private else "conversations.mention",
        external_id=external_id, external_user_id=f"p-{external_id}",
        occurred_at=datetime.now(timezone.utc),
        visibility=Visibility.PRIVATE if private else Visibility.PUBLIC,
        text=text, handle="h", display_name="N", language="en",
    )
    values.update(changes)
    return ReceivedInteraction(**values)


async def _work_row(ready, ctx, external_id) -> str:
    return await ready.migrator.fetch_text(
        "select i.text || '|' || w.status || '|' || w.attempts from conv_interactions i "
        "join conv_intake_work w on w.interaction_id = i.id "
        f"where i.tenant_id = '{ctx.tenant_id}' and i.external_id = '{external_id}'"
    )


@asynccontextmanager
async def _profile_reads_time_out(ready, ctx):
    """A real fault: another connection holds the profile lock and the reader times out.

    Yields a conversation store on its own connections, so only they carry the
    500 ms statement timeout.
    """
    import psycopg

    await ready.migrator.execute("alter role kazsocial_app set statement_timeout = '500ms'")
    database = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": ready.vault})
    admin = await psycopg.AsyncConnection.connect(ready.vault._values[_REF])
    try:
        async with admin.transaction():
            await admin.execute("select kazsocial_profile_lock(%s)", (ctx.tenant_id,))
            yield PostgresConversationStore(
                {"database": database}, registries=ready.started.registries,
            )
    finally:
        await admin.close()
        await database.close()
        await ready.migrator.execute("alter role kazsocial_app reset statement_timeout")


# -- 1 and 2: closed and could-not-tell are different ------------------------------


def test_a_profile_read_error_keeps_the_message_and_retries(ready) -> None:
    """A statement timeout on the profile read released the private text and finished the work."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        flows = _Flows()
        poll = _Poll((_item("dm-1"),))
        await Host(_Registry(poll), store, flows).poll(ctx, account)
        async with _profile_reads_time_out(ready, ctx) as slow:
            assert await Host(_Registry(poll), slow, flows).drain(ctx, account) == 0
        assert flows.ran == []
        assert await _work_row(ready, ctx, "dm-1") == "a made-up private question|pending|0"
        later = await ready.migrator.fetch_text(
            "select (next_attempt_at > queued_at)::text from conv_intake_work "
            f"where tenant_id = '{ctx.tenant_id}'"
        )
        assert later == "true"
        await ready.migrator.execute(
            "update conv_intake_work set next_attempt_at = null "
            f"where tenant_id = '{ctx.tenant_id}'"
        )
        assert await Host(_Registry(poll), store, flows).drain(ctx, account) == 1
        assert len(flows.ran) == 1

    run(scenario())


class _Webhook(_Registry):
    """A webhook network that reports the items it was given."""

    def __init__(self, items) -> None:
        super().__init__(self)
        self.items = items

    def intake(self, network_id: str) -> str:
        del network_id
        return "webhook"

    async def verify_webhook(self, headers, body) -> bool:
        del headers, body
        return True

    async def receive(self, headers, body):
        del headers, body
        return tuple(self.items)


def test_a_webhook_that_could_not_be_stored_is_not_accepted(ready) -> None:
    """The same swallowed error answered success, so the platform never delivered it again."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        hook = _Webhook((_item("hook-1"),))
        async with _profile_reads_time_out(ready, ctx) as slow:
            with pytest.raises(Exception) as raised:
                await Host(hook, slow, _Flows()).webhook(ctx, account, {}, b"{}")
        assert "private question" not in str(raised.value)
        assert await _work_row(ready, ctx, "hook-1") == ""
        # The platform delivers it again, and it is stored.
        await Host(hook, store, _Flows()).webhook(ctx, account, {}, b"{}")
        assert await _work_row(ready, ctx, "hook-1") == "a made-up private question|pending|0"

    run(scenario())


# -- 3: one queued task per organisation -------------------------------------------


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="faults",
    )


class _NoFlows:
    async def _resume_completed(self, ctx) -> int:
        return 0


class _WorkHost:
    """One stored item per organisation, unless a test says otherwise."""

    def __init__(self) -> None:
        self.started: list[tuple[str, str]] = []
        self.done: set[str] = set()
        self.failing: set[str] = set()
        self.tasks = 0

    async def due_accounts(self, ctx):
        return () if str(ctx.tenant_id) in self.done else ("a",)

    async def account_open(self, ctx, account) -> bool:
        return True

    async def next_work_at(self, ctx):
        return None

    async def drain(self, ctx, account, *, lease_s: float = 60.0) -> int:
        tenant = str(ctx.tenant_id)
        self.started.append((tenant, str(account)))
        self.tasks = max(self.tasks, len(asyncio.all_tasks()))
        await asyncio.sleep(0)
        if tenant in self.failing:
            raise RuntimeError("made-up failure")
        if tenant in self.done:
            return 0
        self.done.add(tenant)
        return 1


def _tasks() -> tuple[int, int, int]:
    """All tasks, unit tasks, and the most unit tasks any one organisation has."""
    tasks = asyncio.all_tasks()
    keys = Counter(
        task.get_coro().cr_frame.f_locals["key"] for task in tasks
        if task.get_coro().__name__ == "_guarded" and task.get_coro().cr_frame is not None
    )
    return len(tasks), sum(keys.values()), max(keys.values(), default=0)


async def _until(condition) -> None:
    """Wait for *condition*. The bound only stops a broken test from hanging."""
    async with asyncio.timeout(120):
        while not condition():
            await asyncio.sleep(0.005)


def test_thousands_of_organisations_queue_one_task_each() -> None:
    """2,000 organisations made 1,000,480 tasks, and a failing one ignored its back-off."""

    async def scenario() -> None:
        host = _WorkHost()
        organisations = [_ctx() for _ in range(2000)]
        bad = organisations[1000]
        host.failing.add(str(bad.tenant_id))
        worker = RuntimeWorker(
            host, _NoFlows(), organisations=organisations, max_units=4, idle_s=300,
        )
        peak = units = each = 0
        worker.start()
        async with asyncio.timeout(120):
            while len(host.done) < 1999:
                total, queued, most = _tasks()
                peak, units, each = max(peak, total), max(units, queued), max(each, most)
                await asyncio.sleep(0.005)
        peak = max(peak, host.tasks)
        await worker.stop()
        runs = Counter(tenant for tenant, _ in host.started)
        assert each == 1, "an organisation had two queued tasks"
        assert units <= 2000, units
        # Besides the unit tasks, only the passes that wait for them: never more.
        assert peak <= 2 * 2000 + 20, peak
        assert runs[str(bad.tenant_id)] == 1, "the failing organisation ignored its back-off"
        # Each organisation runs its item, and at most looks once more.
        assert max(runs.values()) <= 3, runs.most_common(3)

    asyncio.run(scenario())


def test_stop_starts_no_queued_unit() -> None:
    """Units already queued for a place started during stop."""

    async def scenario() -> None:
        release = asyncio.Event()

        class _Held(_WorkHost):
            async def drain(self, ctx, account, *, lease_s: float = 60.0) -> int:
                self.started.append((str(ctx.tenant_id), str(account)))
                await release.wait()
                return 1

        host = _Held()
        worker = RuntimeWorker(
            host, _NoFlows(), organisations=[_ctx() for _ in range(2000)],
            max_units=2, idle_s=300,
        )
        worker.start()
        await _until(lambda: len(host.started) == 2)
        stopping = asyncio.create_task(worker.stop())
        await asyncio.sleep(0)
        release.set()
        await stopping
        assert len(host.started) == 2

    asyncio.run(scenario())


# -- 4: a failing organisation read ------------------------------------------------


def test_a_failing_tenant_read_backs_off_and_keeps_the_organisations(caplog) -> None:
    """13,886 calls in one second, the full error text logged, an exception never retrieved."""

    async def scenario() -> None:
        calls = 0
        fail = False
        known = uuid4()
        unretrieved: list = []
        asyncio.get_running_loop().set_exception_handler(
            lambda loop, context: unretrieved.append(context)
        )

        async def tenants():
            nonlocal calls
            calls += 1
            if fail:
                raise RuntimeError("row value SECRET-TEXT")
            return [known]

        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        host = _WorkHost()
        worker = RuntimeWorker(
            host, _NoFlows(), tenants=tenants, clock=lambda: now, idle_s=1,
        )
        await worker.pass_once()
        fail = True
        host.done.clear()
        # The known organisation is still served, and the read is not repeated.
        for _ in range(50):
            await worker.pass_once()
            host.done.clear()
        assert calls == 2, calls
        assert len(host.started) == 51
        assert worker.next_due() is not None and worker.next_due() > now
        waits = []
        for _ in range(4):
            before = calls
            step = 0
            while calls == before:
                step += 1
                now += timedelta(seconds=1)
                await worker.pass_once()
            waits.append(step)
        assert waits == [5, 10, 20, 40], waits
        worker.start()
        for _ in range(100):
            worker.wake(_ctx())
            await asyncio.sleep(0)
        await worker.stop()
        import gc

        gc.collect()
        await asyncio.sleep(0)
        assert unretrieved == []

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert "SECRET-TEXT" not in caplog.text
    assert "RuntimeError" in caplog.text


# -- 5: every item has a deadline --------------------------------------------------


def test_the_item_deadline_is_longer_than_a_send_and_bounded() -> None:
    assert 120.0 <= host_module.ITEM_DEADLINE_S <= host_module.ITEM_DEADLINE_MAX_S <= 3600.0
    for given, kept in ((None, host_module.ITEM_DEADLINE_S), (0, host_module.ITEM_DEADLINE_S),
                        (-1, host_module.ITEM_DEADLINE_S), (5, 5.0),
                        (10**9, host_module.ITEM_DEADLINE_MAX_S)):
        assert Host(None, None, None, item_deadline_s=given).item_deadline_s == kept


class _Queues(_OpenProfile):
    """One claimed intake row per organisation, kept the way the store keeps it."""

    def __init__(self) -> None:
        self.rows: dict[str, _Leased] = {}

    def of(self, ctx) -> _Leased:
        return self.rows.setdefault(str(ctx.tenant_id), _Leased())

    async def claim_intake_work(self, ctx, account_id, skip, *, lease_s=60.0):
        row = self.of(ctx)
        if row.interaction in skip:
            return None
        return await row.claim_intake_work(ctx, account_id, skip, lease_s=lease_s)

    async def renew_intake_work(self, ctx, claim, *, lease_s=60.0):
        return await self.of(ctx).renew_intake_work(ctx, claim, lease_s=lease_s)

    async def finish_intake_work(self, ctx, claim):
        return await self.of(ctx).finish_intake_work(ctx, claim)

    async def release_intake_work(self, ctx, claim, *, retry=True, error="", **kept):
        return await self.of(ctx).release_intake_work(ctx, claim, retry=retry, error=error, **kept)

    async def release_interaction_text(self, ctx, interaction_id):
        pass

    async def get_interaction(self, ctx, interaction_id):
        return await self.of(ctx).get_interaction(ctx, interaction_id)

    async def due_intake_accounts(self, ctx):
        return () if self.of(ctx).status == "done" else ("acct",)


def test_hung_items_give_their_places_back(monkeypatch) -> None:
    """Two places and two hung organisations: nobody else was ever served."""
    monkeypatch.setattr(host_module, "ITEM_DEADLINE_S", 0.2)

    async def scenario() -> None:
        hung = [_ctx(), _ctx()]
        healthy = _ctx()
        served: list[str] = []

        class _Hang:
            async def run(self, ctx, interaction_id):
                if ctx.tenant_id != healthy.tenant_id:
                    await asyncio.Event().wait()
                served.append(str(ctx.tenant_id))

        store = _Queues()
        worker = RuntimeWorker(
            Host(SimpleNamespace(), store, _Hang()), _Hang(),
            organisations=[*hung, healthy], max_units=2, idle_s=1,
        )
        worker.start()
        try:
            await _until(lambda: served)
            await _until(lambda: all(store.of(ctx).released for ctx in hung))
        finally:
            await worker.stop()
        assert all(store.of(ctx).status == "pending" for ctx in hung)

    asyncio.run(asyncio.wait_for(scenario(), 30))


def test_hung_completion_work_gives_its_place_back(monkeypatch) -> None:
    """The unit's completion work can send too, and has the same deadline."""
    monkeypatch.setattr(host_module, "ITEM_DEADLINE_S", 0.2)

    async def scenario() -> None:
        hung, healthy = _ctx(), _ctx()

        class _Resume:
            async def _resume_completed(self, ctx) -> int:
                if ctx.tenant_id == hung.tenant_id:
                    await asyncio.Event().wait()
                return 0

        host = _WorkHost()
        host.item_deadline_s = 0.2
        worker = RuntimeWorker(
            host, _Resume(), organisations=[hung, healthy], max_units=1, idle_s=1,
        )
        worker.start()
        try:
            await _until(lambda: str(healthy.tenant_id) in host.done)
        finally:
            await worker.stop()

    asyncio.run(asyncio.wait_for(scenario(), 30))


def test_a_deadline_never_sends_twice(monkeypatch) -> None:
    """The request left, then the answer hung: the effect stays running and is not repeated."""
    monkeypatch.setattr(host_module, "ITEM_DEADLINE_S", 0.2)

    async def scenario() -> None:
        store, journal = _Leased(), _Journal()
        effects = EffectService(journal, _NoSwitch(), None)
        flows = _SendingFlows(effects, journal)
        host = Host(SimpleNamespace(), store, flows)
        # The send has left: the run is past `entered` and hangs before its answer.
        assert await host.drain(_ctx(), "acct", max_items=1) == 0
        assert flows.entered.is_set() and flows.attempts == 1
        assert store.status == "pending" and len(store.released) == 1
        assert [row.status for row in journal.rows.values()] == [EffectStatus.RUNNING]
        flows.release.set()
        await _turns()
        assert flows.sends == 0, "the cancelled hand kept going"
        await host.drain(_ctx(), "acct")
        assert flows.attempts == 2 and flows.sends == 0
        assert journal.reconciled, "the running effect was not asked about"

    asyncio.run(asyncio.wait_for(scenario(), 30))


def test_a_real_send_cut_off_by_the_deadline_is_not_repeated(ready, monkeypatch) -> None:
    """The same, with the real flows, governor, journal and database."""
    monkeypatch.setattr(host_module, "ITEM_DEADLINE_S", 5.0)

    async def scenario() -> None:
        world = await _delivery_world(ready, "deadline")

        class _Deliver:
            async def run(self, ctx, interaction_id):
                assert interaction_id == world.interaction.id
                await world.flows._send(
                    ctx, world.interaction, world.draft, world.version, None,
                    "flows.answer", "conversations.reply",
                )

        store = PostgresConversationStore(
            {"database": ready.app}, registries=ready.started.registries,
        )
        host = Host(SimpleNamespace(), store, _Deliver())
        tenant = world.ctx.tenant_id
        row = (
            "select status || '|' || attempts from conv_intake_work "
            f"where interaction_id = '{world.interaction.id}'"
        )
        effects = (
            "select string_agg(status, ',') from effect_journal "
            f"where tenant_id = '{tenant}' and idempotency_key like '%{world.interaction.id}%'"
        )
        try:
            assert await host.drain(world.ctx, world.account_id, max_items=1) == 0
            assert len(world.sender.sent) == 1
            assert await ready.migrator.fetch_text(row) == "pending|1"
            assert await ready.migrator.fetch_text(effects) == "running"
            world.sender.release.set()
            await ready.migrator.execute(
                "update conv_intake_work set next_attempt_at = null "
                f"where interaction_id = '{world.interaction.id}'"
            )
            await host.drain(world.ctx, world.account_id, max_items=1)
            assert len(world.sender.sent) == 1, "the reply was sent a second time"
            assert await ready.migrator.fetch_text(effects) == "running"
        finally:
            if world.sender._conn is not None:
                await world.sender._conn.close()

    run(scenario())


# -- 6: one account does not starve another ----------------------------------------


@pytest.mark.parametrize("failing", [False, True])
def test_a_woken_or_failing_account_does_not_starve_another(failing) -> None:
    """Steady wakes on A: 188 units for A, none for B, which had due work."""

    async def scenario() -> None:
        ctx = _ctx()
        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        ran: list[str] = []

        class _Two(_WorkHost):
            async def due_accounts(self, ctx):
                return ("B",)

            async def drain(self, ctx, account, *, lease_s: float = 60.0) -> int:
                ran.append(account)
                if account == "A":
                    worker.wake(ctx, "A")
                    if failing:
                        raise RuntimeError("made-up failure")
                return 1

        worker = RuntimeWorker(_Two(), _NoFlows(), clock=lambda: now)
        worker.wake(ctx, "A")
        for _ in range(20):
            await worker.pass_once()
            now += timedelta(seconds=600)
        counts = Counter(ran)
        assert counts["B"] >= 8 and counts["A"] >= 8, counts

    asyncio.run(scenario())


# -- 7: one bad item does not stop its account -------------------------------------


def _poll_item(external_id, text="fine", **changes):
    return _item(external_id, text, private=False, **changes)


async def _stored(ready, ctx) -> dict[str, str]:
    """``external_id -> text|work status`` for one organisation."""
    found = await ready.migrator.fetch_text(
        "select coalesce(json_object_agg(i.external_id, i.text || '|' || w.status)::text, '{}') "
        "from conv_interactions i join conv_intake_work w on w.interaction_id = i.id "
        f"where i.tenant_id = '{ctx.tenant_id}'"
    )
    return json.loads(found)


async def _cursor(ready, ctx) -> str:
    return await ready.migrator.fetch_text(
        f"select cursor from conv_intake_cursors where tenant_id = '{ctx.tenant_id}'"
    )


@pytest.mark.parametrize("route", ["poll", "webhook"])
def test_a_nul_is_removed_from_every_received_text(ready, route) -> None:
    """One NUL character blocked the account's polling for ever."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        dirty = _poll_item(
            "bad\x00-1", "a\x00b", external_user_id="us\x00er", handle="h\x00",
            display_name="N\x00", language="e\x00n", conversation_external_id="th\x00read",
            in_reply_to_external_id="par\x00ent",
        )
        items = (_poll_item("ok-1"), dirty, _poll_item("ok-2"))
        if route == "poll":
            await Host(_Registry(_Poll(items)), store, _Flows()).poll(ctx, account)
        else:
            await Host(_Webhook(items), store, _Flows()).webhook(ctx, account, {}, b"{}")
        assert await _stored(ready, ctx) == {
            "ok-1": "fine|pending", "bad-1": "ab|pending", "ok-2": "fine|pending",
        }
        assert await _cursor(ready, ctx) == ("cursor-1" if route == "poll" else "ok-2")

    run(scenario())


_LONG = "x" * 5000 + str(uuid4())
_BAD_ITEMS = {
    "text_too_long": dict(text="y" * 200_001),
    "text_surrogate": dict(text="a\ud800b"),
    "text_not_text": dict(text=b"bytes"),
    "id_too_long": dict(external_id=_LONG),
    "id_surrogate": dict(external_id="id-\udfff"),
    "id_only_nul": dict(external_id="\x00"),
    "person_too_long": dict(external_user_id=_LONG),
    "thread_too_long": dict(conversation_external_id=_LONG),
    "reply_surrogate": dict(in_reply_to_external_id="\ud800"),
    "no_time": dict(occurred_at=None),
    "time_not_a_time": dict(occurred_at="yesterday"),
    "time_before_the_calendar": dict(
        occurred_at=datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=14))),
    ),
}

#: A value that is only a label is repaired, and the item is handed on as usual.
_REPAIRED_ITEMS = {
    "handle_too_long": dict(handle=_LONG),
    "handle_surrogate": dict(handle="h\ud800"),
    "name_surrogate": dict(display_name="\udc00"),
    "language_too_long": dict(language=_LONG),
    "naive_time": dict(occurred_at=datetime(2026, 12, 22, 10, 0)),
    "window_not_a_time": dict(conversation_external_id="t", reply_window_ends_at="soon"),
}


def _changed(changes: dict):
    values = dict(changes)
    external_id = values.pop("external_id", "odd")
    return _poll_item(external_id, values.pop("text", "a made-up question"), **values)


@pytest.mark.parametrize("name", list(_BAD_ITEMS))
def test_one_unstorable_item_is_recorded_without_its_text(ready, name) -> None:
    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        items = (_poll_item("ok-1"), _changed(_BAD_ITEMS[name]), _poll_item("ok-2"))
        host = Host(_Registry(_Poll(items)), store, _Flows())
        await host.poll(ctx, account)
        await host.poll(ctx, account)  # the same report again stores nothing more
        stored = await _stored(ready, ctx)
        assert stored.pop("ok-1") == stored.pop("ok-2") == "fine|pending"
        assert list(stored.values()) == ["|failed"], stored
        assert await _cursor(ready, ctx) == "cursor-1"
        flows = _Flows()
        assert await Host(_Registry(_Poll(())), store, flows).drain(ctx, account) == 2
        assert len(flows.ran) == 2, "something was drafted from the unreadable item"

    run(scenario())


@pytest.mark.parametrize("name", list(_REPAIRED_ITEMS))
def test_a_bad_label_is_repaired_and_the_item_is_handed_on(ready, name) -> None:
    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        items = (_changed(_REPAIRED_ITEMS[name]), _poll_item("ok-1"))
        await Host(_Registry(_Poll(items)), store, _Flows()).poll(ctx, account)
        assert await _stored(ready, ctx) == {
            "odd": "a made-up question|pending", "ok-1": "fine|pending",
        }

    run(scenario())


def test_the_direct_store_writes_clean_a_nul_too(ready) -> None:
    """A network service that stores a person itself passes the same cleaning."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        now = datetime.now(timezone.utc)
        person = NetworkPerson(
            id=NetworkPersonId(new_id()), account_id=account, network=NetworkId("x.network"),
            external_user_id="us\x00er", handle="h\x00", first_seen=now, last_seen=now,
        )
        stored = await store.upsert_person(ctx, person)
        assert (await store.find_person(ctx, account, "us\x00er")).id == stored
        assert await store.observe_person(ctx, person) == stored

    run(scenario())


def test_a_batch_about_another_account_is_still_refused_whole(ready) -> None:
    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        items = (_poll_item("ok-1"), _poll_item("x", external_account_id="acct-\x00other"))
        with pytest.raises(PolicyRefused):
            await Host(_Registry(_Poll(items)), store, _Flows()).poll(ctx, account)
        assert await _stored(ready, ctx) == {}

    run(scenario())


# -- a small pool under real concurrency, and stop in the middle of a drain --------


def _pooled(ready, size: int) -> PostgresDatabase:
    return PostgresDatabase({
        "dsn_ref": _APP_REF, "secrets": ready.vault,
        "pool": {"min_size": 0, "max_size": size},
    })


async def _rows(ready, organisations) -> str:
    tenants = ",".join(f"'{ctx.tenant_id}'" for ctx, _store, _account in organisations)
    return await ready.migrator.fetch_text(
        "select coalesce(string_agg(status || ':' || found, ',' order by status), '') from ("
        "select status, count(*) as found from conv_intake_work "
        f"where tenant_id in ({tenants}) group by status) as counted"
    )


async def _stored_work(ready, database, organisations: int, items: int) -> list:
    made = []
    for _ in range(organisations):
        ctx, store, account = await _org(ready, database)
        batch = tuple(_poll_item(f"post-{number}") for number in range(items))
        await Host(_Registry(_Poll(batch)), store, _Flows()).poll(ctx, account)
        made.append((ctx, store, account))
    return made


@pytest.mark.parametrize("size", [1, 2])
def test_a_small_pool_drains_every_organisation_once(ready, size) -> None:
    """Each item is held until its lease was renewed beside it, and runs once.

    The lease is long, so a busy machine or a database clock that jumps cannot
    end it. The renewal is waited for, not guessed from a sleep: a pool that
    leaves it no connection fails here.
    """

    async def scenario() -> None:
        database = _pooled(ready, size)
        try:
            organisations = await _stored_work(ready, database, organisations=4, items=3)
            store = organisations[0][1]
            ran: Counter = Counter()
            renewed: dict = {}

            class _Renewals:
                def __getattr__(self, name):
                    return getattr(store, name)

                async def renew_intake_work(self, ctx, claim, *, lease_s):
                    held = await store.renew_intake_work(ctx, claim, lease_s=60.0)
                    if held:
                        renewed.setdefault(claim.interaction_id, asyncio.Event()).set()
                    return held

            class _QuickRenewal(Host):
                async def _renew(self, ctx, claim, lease_s, lost):
                    await super()._renew(ctx, claim, 0.6, lost)

            class _Reads:
                async def run(self, ctx, interaction_id):
                    ran[interaction_id] += 1
                    await store.get_interaction(ctx, interaction_id)
                    await renewed.setdefault(interaction_id, asyncio.Event()).wait()
                    await store.get_interaction(ctx, interaction_id)

            worker = RuntimeWorker(
                _QuickRenewal(SimpleNamespace(), _Renewals(), _Reads()), _NoFlows(),
                organisations=[ctx for ctx, _s, _a in organisations],
                max_units=database.pool_limit, lease_s=60.0, idle_s=1,
            )
            worker.start()
            try:
                async with asyncio.timeout(90):
                    while await _rows(ready, organisations) != "done:12":
                        await asyncio.sleep(0.1)
            finally:
                await worker.stop()
            assert len(ran) == 12 and set(ran.values()) == {1}, ran
            assert set(renewed) == set(ran)
        finally:
            await database.close()

    run(scenario())


@pytest.mark.parametrize("size", [1, 2])
def test_stop_in_the_middle_of_a_database_drain_gives_every_claim_back(ready, size) -> None:
    """Stop cancels a unit while its statement runs: nothing stays claimed, nothing is lost."""

    async def scenario() -> None:
        database = _pooled(ready, size)
        try:
            organisations = await _stored_work(ready, database, organisations=3, items=2)
            store = organisations[0][1]
            entered = asyncio.Event()

            class _InAStatement:
                async def run(self, ctx, interaction_id):
                    async def work(session):
                        entered.set()
                        await session.execute("select pg_sleep(20)")

                    await database.transaction(ctx, work)

            contexts = [ctx for ctx, _s, _a in organisations]
            worker = RuntimeWorker(
                Host(SimpleNamespace(), store, _InAStatement()), _NoFlows(),
                organisations=contexts, max_units=size, stop_timeout_s=0.3, idle_s=1,
            )
            worker.start()
            await asyncio.wait_for(entered.wait(), 30)
            async with asyncio.timeout(60):
                await worker.stop()
            left = await _rows(ready, organisations)
            assert left == "pending:6", left
            claimed = await ready.migrator.fetch_text(
                "select count(*) from conv_intake_work where claim_token is not null"
                f" and tenant_id in ({','.join(repr(str(c.tenant_id)) for c in contexts)})"
            )
            assert claimed == "0"
            # The pool still serves, and a new worker finishes what was kept.
            await ready.migrator.execute(
                "update conv_intake_work set next_attempt_at = null where status = 'pending'"
            )
            flows = _Flows()
            again = RuntimeWorker(
                Host(SimpleNamespace(), store, flows), _NoFlows(),
                organisations=contexts, max_units=size, idle_s=1,
            )
            again.start()
            try:
                async with asyncio.timeout(60):
                    while await _rows(ready, organisations) != "done:6":
                        await asyncio.sleep(0.1)
            finally:
                await again.stop()
            assert len(flows.ran) == len(set(flows.ran)) == 6
        finally:
            await database.close()

    run(scenario())


def test_a_person_who_could_not_be_read_keeps_the_message(ready) -> None:
    """The flows refuse an unreadable person; the drain took that for a lasting refusal."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        await Host(_Registry(_Poll((_item("dm-2"),))), store, _Flows()).poll(ctx, account)

        class _Unreadable:
            async def run(self, ctx, interaction_id):
                raise PolicyRefused("made up", policy_id="conversations.person.unreadable")

        assert await Host(None, store, _Unreadable()).drain(ctx, account) == 0
        assert await _work_row(ready, ctx, "dm-2") == "a made-up private question|pending|0"

    run(scenario())
