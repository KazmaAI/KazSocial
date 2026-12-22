"""Intake and worker faults: a passing fault never erases, drops or starves work.

Each test states a failure a review reproduced. The database tests use the
real schema and real row-level security; the worker tests use a fake host and
count tasks and units, never elapsed time.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId, new_id
from kazmax.modules.conversations.adapters.postgres import PostgresConversationStore
from kazmax.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    NetworkId,
    ReceivedInteraction,
    Visibility,
)
from kazmax.modules.profiles.services.profiles import apply_profile, load_registered
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.runtime.services.worker import RuntimeWorker
from kazmax.modules.storage.adapters.postgres import PostgresDatabase
from test_runtime_repair import _APP_REF, _REF, _Flows, _Poll, _Registry, ready, run  # noqa: F401


# -- the database world -----------------------------------------------------------


async def _org(ready: SimpleNamespace, database=None):
    """A new organisation with the personal profile and one connected account."""
    tenant, workspace = uuid4(), uuid4()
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
        network=NetworkId("x.network"), external_id="acct-1", handle="madeup",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
    ))
    return ctx, store, account


def _item(external_id, text="a made-up private question", *, private=True, **changes):
    values = dict(
        network=NetworkId("x.network"), external_account_id="acct-1",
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

    await ready.migrator.execute("alter role kazmax_app set statement_timeout = '500ms'")
    database = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": ready.vault})
    admin = await psycopg.AsyncConnection.connect(ready.vault._values[_REF])
    try:
        async with admin.transaction():
            await admin.execute("select kazmax_profile_lock(%s)", (ctx.tenant_id,))
            yield PostgresConversationStore(
                {"database": database}, registries=ready.started.registries,
            )
    finally:
        await admin.close()
        await database.close()
        await ready.migrator.execute("alter role kazmax_app reset statement_timeout")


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
        assert await _work_row(ready, ctx, "dm-1") == "a made-up private question|pending|1"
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
