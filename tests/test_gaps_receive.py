"""The gaps the outside modules found on the receiving side (docs/progress-gaps-receive.md)."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import test_gap_events as events
import test_inbound_events as inbound
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.conversations.ports import EventEffect, FetchResult, Visibility
from test_private_approval import ready, run  # noqa: F401  (the module fixture)


class _Net(events._Net):
    """The made-up adapter, with a kind for an account deleted on the network."""

    @property
    def EVENT_EFFECTS(self):  # noqa: N802
        return {**events._Net.EVENT_EFFECTS.fget(self), "made.gone": EventEffect.DELETES_PERSON}


async def _world(ready, mode: str = "webhook"):
    world = await events._world(ready, mode)
    adapter = _Net()
    adapter.names = world.adapter.names
    world.adapter = world.host._registry.adapter = adapter
    return world


# -- P2: a deleted person ------------------------------------------------------


def _gone(person: str = "p1", at: datetime | None = None):
    return inbound._message(f"gone-{person}", person=person, text="", kind="made.gone", at=at)


def _said(external: str, text: str = "my words", person: str = "p1", at=None, private=True):
    item = inbound._message(
        external, text=text, person=person, at=at, handle="ann", display_name="Ann",
        kind="conversations.private_message" if private else "conversations.mention")
    return replace(item, visibility=Visibility.PRIVATE if private else Visibility.PUBLIC)


async def _rows(ready, world, sql: str) -> str:
    return await ready.migrator.fetch_text(sql.format(account=world.account.id))


_WORDS = (
    "select coalesce(string_agg(external_id || ':' || text || ':' || "
    "(deleted_on_network_at is not null)::text, ',' order by external_id), '') "
    "from conv_interactions where account_id = '{account}'")
_PEOPLE = (
    "select coalesce(string_agg(external_user_id || ':' || handle || ':' || display_name "
    "|| ':' || array_to_string(tags, '+'), ',' order by external_user_id), '') "
    "from conv_people where account_id = '{account}' and external_user_id = '{who}'")


@pytest.mark.parametrize("off", [False, True])
def test_a_deleted_person_leaves_nothing_behind(ready, off) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, _said("m1"), _said("m2", private=False))
        interaction = await world.store.interaction_by_external_id(
            world.ctx, world.account.id, "m1")
        draft = await _drafted(ready, world, interaction)
        if off:
            await ready.migrator.execute(
                f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await inbound._deliver(world, _gone())
        assert await _rows(ready, world, _WORDS) == "m1::true,m2::true"
        assert await _rows(ready, world, _PEOPLE.replace("{who}", "p1")) == "p1:::"
        assert await _rows(ready, world, (
            "select count(*)::text from conv_handles h join conv_people p on p.id = h.person_id "
            "where p.account_id = '{account}'")) == "0"
        assert await ready.migrator.fetch_text(
            "select d.state || ':' || v.text from conv_drafts d join conv_draft_versions v "
            f"on v.draft_id = d.id where d.id = '{draft}'") == "discarded:"
        assert await _rows(ready, world, (
            "select coalesce(string_agg(distinct status, ','), '') from conv_intake_work "
            "where account_id = '{account}'")) == "cancelled"

    run(body())


async def _drafted(ready, world, interaction):
    from kazsocial.kernel.ids import new_id

    draft = new_id()
    await ready.migrator.execute(
        "insert into conv_drafts (id, tenant_id, account_id, action, in_reply_to_id) values "
        f"('{draft}', '{world.ctx.tenant_id}', '{world.account.id}', 'conversations.reply', "
        f"'{interaction.id}')")
    await ready.migrator.execute(
        "insert into conv_draft_versions (id, tenant_id, draft_id, number, text, language, written_at) "
        f"values ('{new_id()}', '{world.ctx.tenant_id}', '{draft}', 1, 'Dear Ann', 'en', now())")
    return draft


def test_the_same_person_returning_is_a_new_person(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        before = datetime.now(timezone.utc) - timedelta(hours=1)
        await inbound._deliver(world, _said("m1", at=before))
        await ready.migrator.execute(
            f"update conv_people set tags = '{{vip}}' where account_id = '{world.account.id}'")
        await inbound._deliver(world, _gone(at=before + timedelta(minutes=1)))
        # A message from before the deletion arrives late: no word of it is kept.
        await inbound._deliver(world, _said("late", at=before))
        assert await _rows(ready, world, _WORDS) == "late::true,m1::true"
        await inbound._deliver(world, _said("m3", "hello again"))
        assert await _rows(ready, world, _WORDS) == "late::true,m1::true,m3:hello again:false"
        assert await _rows(ready, world, _PEOPLE.replace("{who}", "p1")) == "p1:ann:Ann:"
        # The old report delivered again erases nothing of the new person.
        await inbound._deliver(world, _gone(at=before + timedelta(minutes=1)))
        assert "m3:hello again:false" in await _rows(ready, world, _WORDS)
        await inbound._deliver(world, _said("old", at=before))
        assert "old::true" in await _rows(ready, world, _WORDS)
        await inbound._deliver(world, _gone())
        assert "m3::true" in await _rows(ready, world, _WORDS)

    run(body())


def test_an_opt_out_survives_the_deletion_of_the_person(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        before = datetime.now(timezone.utc) - timedelta(hours=1)
        await inbound._deliver(world, _said("m1", "stop", at=before))
        await inbound._deliver(world, _gone(at=before + timedelta(minutes=1)))
        await inbound._deliver(world, _said("m2", "hello again"))
        # The row and the network id stay, with no name (docs/progress-gaps-receive.md).
        assert await _rows(ready, world, _PEOPLE.replace("{who}", "p1")) == "p1:::never_reply"

    run(body())


# -- P3: opting out in public --------------------------------------------------


@pytest.mark.parametrize("text, stops", [
    ("@acct stop", True), ("@acct, stop replying to me", True), ("@acct please stop", True),
    ("@acct @other stop replying to me", True), ("@acct توقف عن الرد علي", True),
    ("@acct إيقاف", True), ("@acct توقف", True),
    ("@acct stop by the shop tomorrow?", False), ("@acct when do you stop taking orders?", False),
    ("@acct توقف الجهاز", False), ("@acct cancel my order please", False),
])
def test_a_public_answer_to_the_account_can_opt_out(ready, text, stops) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, _said("m1", text, private=False))
        tags = await events._tags(ready, world)
        assert (tags == "never_reply") is stops, tags

    run(body())


def test_a_public_stop_counts_only_when_it_is_addressed(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        public = "conversations.public_reply"
        other = replace(_said("m1", "@someone stop", person="a", private=False), kind=public)
        nobody = replace(_said("m2", "stop", person="b", private=False), kind=public)
        named = replace(_said("m3", "@acct stop", person="c", private=False), kind=public)
        await events._publication(world, "ours-1")
        reply = replace(
            _said("m4", "stop", person="d", private=False), kind=public,
            in_reply_to_external_id="ours-1")
        await inbound._deliver(world, other, nobody, named, reply)
        assert [await events._tags(ready, world, who) for who in "abcd"] == [
            "", "", "never_reply", "never_reply"]

    run(body())


def test_a_public_opt_out_is_honoured_while_the_account_is_off(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await ready.migrator.execute(
            f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await inbound._deliver(world, _said("m1", "@acct stop replying to me", private=False))
        assert await events._tags(ready, world) == "never_reply"

    run(body())


# -- P1: the runtime polls by itself -------------------------------------------


class _Polled:
    """A made-up polled network: what it says for each account, and who asked."""

    EVENT_EFFECTS: dict = {}
    UNBLOCKING_KINDS = frozenset()

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.mine: dict[str, str] = {}
        self.behaviour: dict[str, object] = {}
        self.delay_s = 0.0

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, cursor
        key = str(account_id)
        self.calls.append(key)
        how = self.behaviour.get(key)
        if how == "hang":
            await asyncio.sleep(3600)
        if isinstance(how, BaseException):
            raise how
        await asyncio.sleep(self.delay_s)
        if key not in self.mine:
            return FetchResult(interactions=(), cursor=None)
        external = self.mine[key]
        return FetchResult(
            interactions=(inbound._message(f"new-{external}", account=external),), cursor="next")

    def count(self, account) -> int:
        return self.calls.count(str(account.id))


def _runtime(ready, adapter, **needs):  # noqa: F811
    from kazsocial.composition import RuntimeNeeds, build_runtime

    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries, modules=ready.started.modules,
        secrets=object(), models=object(), policies=object(), moderation=object(), idle_s=1.0, **needs,
    ))
    runtime.registry._networks["x.network"] = adapter
    return runtime


async def _polled_org(ready, adapter, external: str):  # noqa: F811
    ctx, store = await inbound._org(ready)
    account = await inbound._account(ctx, store, external)
    adapter.mine[str(account.id)] = external
    return SimpleNamespace(ctx=ctx, store=store, account=account)


async def _until(check, seconds: float = 15.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + seconds
    while not await check():
        assert loop.time() < end, "it did not happen in time"
        await asyncio.sleep(0.1)


def _stored(ready, org):  # noqa: F811
    async def check() -> bool:
        return await ready.migrator.fetch_text(
            "select count(*)::text from conv_interactions "
            f"where account_id = '{org.account.id}'") == "1"

    return check


async def _schedule(ready, account) -> tuple[float, int]:  # noqa: F811
    """Seconds until the next poll by the database's clock, and the failures."""
    found = await ready.migrator.fetch_text(
        "select extract(epoch from next_poll_at - clock_timestamp())::int || ' ' || failures "
        f"from conv_poll_schedule where account_id = '{account.id}' and claim_id is null")
    if not found:
        return -1.0, -1
    seconds, failures = found.split()
    return float(seconds), int(failures)


def _recorded(ready, account, failures: int = 0):  # noqa: F811
    async def check() -> bool:
        seconds, found = await _schedule(ready, account)
        return found == failures and seconds > 0

    return check


async def _make_due(ready, account) -> None:  # noqa: F811
    await ready.migrator.execute(
        "update conv_poll_schedule set next_poll_at = clock_timestamp() "
        f"where account_id = '{account.id}'")


def test_start_fetches_new_messages_and_keeps_fetching(ready) -> None:  # noqa: F811
    async def body() -> None:
        adapter = _Polled()
        org = await _polled_org(ready, adapter, "a-start")
        runtime = _runtime(ready, adapter)
        await runtime.start()
        try:
            await _until(_stored(ready, org))
            await _until(_recorded(ready, org.account))
            assert 50 <= (await _schedule(ready, org.account))[0] <= 60
            assert adapter.count(org.account) == 1
            await _make_due(ready, org.account)

            async def again() -> bool:
                return adapter.count(org.account) == 2

            await _until(again)
            await _until(_recorded(ready, org.account))
        finally:
            await runtime.stop()
        # The next time survives a restart.
        runtime = _runtime(ready, adapter)
        await runtime.start()
        await asyncio.sleep(2.5)
        await runtime.stop()
        assert adapter.count(org.account) == 2

    run(body())


def test_two_workers_never_poll_one_account_together(ready) -> None:  # noqa: F811
    async def body() -> None:
        adapter = _Polled()
        adapter.delay_s = 2.0
        org = await _polled_org(ready, adapter, "a-two")
        first, second = _runtime(ready, adapter), _runtime(ready, adapter)
        await first.start()
        await second.start()
        try:
            await _until(_stored(ready, org))
            await asyncio.sleep(1.5)
            assert adapter.count(org.account) == 1
        finally:
            await first.stop()
            await second.stop()

    run(body())


def test_a_failing_or_hanging_account_delays_no_other(ready) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.kernel.errors import RefusedBeforeEffect

        adapter = _Polled()
        hangs = await _polled_org(ready, adapter, "a-hang")
        fails = await inbound._account(hangs.ctx, hangs.store, "a-fail")
        told = await inbound._account(hangs.ctx, hangs.store, "a-told")
        other = await _polled_org(ready, adapter, "a-other")
        adapter.behaviour[str(hangs.account.id)] = "hang"
        adapter.behaviour[str(fails.id)] = RuntimeError("secret words")
        adapter.behaviour[str(told.id)] = RefusedBeforeEffect(
            "later", reason="rate_limited",
            not_before=datetime.now(timezone.utc) + timedelta(hours=2))
        runtime = _runtime(ready, adapter, poll_deadline_s=4.0)
        await runtime.start()
        try:
            await _until(_stored(ready, other), 3.5)
            await _until(_recorded(ready, fails, 1), 3.5)
            assert 100 <= (await _schedule(ready, fails))[0] <= 120
            await _until(_recorded(ready, told, 1), 3.5)
            assert (await _schedule(ready, told))[0] > 7000
            await _until(_recorded(ready, hangs.account, 1))
            await _make_due(ready, fails)
            await _until(_recorded(ready, fails, 2))
            assert 220 <= (await _schedule(ready, fails))[0] <= 240
        finally:
            await runtime.stop()

    run(body())


def test_a_networks_own_longer_interval_is_kept(ready) -> None:  # noqa: F811
    async def body() -> None:
        adapter = _Polled()
        adapter.POLL_INTERVAL_S = 900
        org = await _polled_org(ready, adapter, "a-slow")
        runtime = _runtime(ready, adapter, poll_s=15)
        await runtime.start()
        try:
            await _until(_recorded(ready, org.account))
            assert (await _schedule(ready, org.account))[0] > 880
        finally:
            await runtime.stop()

    run(body())


def test_closed_accounts_are_left_alone_and_stop_gives_claims_back(ready) -> None:  # noqa: F811
    async def body() -> None:
        adapter = _Polled()
        gone = await _polled_org(ready, adapter, "a-off")
        suspended = await _polled_org(ready, adapter, "a-held")
        busy = await _polled_org(ready, adapter, "a-busy")
        adapter.behaviour[str(busy.account.id)] = "hang"
        await ready.migrator.execute(
            f"update conv_accounts set status = 'disconnected' where id = '{gone.account.id}'")
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{suspended.ctx.tenant_id}'")
        runtime = _runtime(ready, adapter)
        await runtime.start()

        async def asked() -> bool:
            return adapter.count(busy.account) == 1

        await _until(asked)
        await asyncio.sleep(1.5)
        await asyncio.wait_for(runtime.stop(), 10)
        assert adapter.count(gone.account) == adapter.count(suspended.account) == 0
        # The claim is back, and the platform is not asked again at once.
        assert (await _schedule(ready, busy.account))[0] > 0

    run(body())


def test_many_polls_leave_most_database_connections_free(ready) -> None:  # noqa: F811
    async def body() -> None:
        adapter = _Polled()
        orgs = [await _polled_org(ready, adapter, f"a-many-{n}") for n in range(12)]
        adapter.behaviour[str(orgs[0].account.id)] = "hang"
        runtime = _runtime(ready, adapter)
        pool = runtime.database.pool_limit
        inside, most = 0, 0

        def counted(call):
            async def used(*args, **kwargs):
                nonlocal inside, most
                inside, most = inside + 1, max(most, inside + 1)
                try:
                    await asyncio.sleep(0.05)
                    return await call(*args, **kwargs)
                finally:
                    inside -= 1
            return used

        host = runtime.host
        # Only a poll calls these. The worker reads the accounts for its own work too.
        for name in ("claim_polls", "finish_poll", "_take"):
            setattr(host, name, counted(getattr(host, name)))
        await runtime.start()
        try:
            for org in orgs[1:]:
                await _until(_stored(ready, org))
        finally:
            await runtime.stop()
        assert 1 <= most <= max(1, pool // 3)

    run(body())


def test_a_poll_that_queues_for_the_database_is_not_a_failure_of_its_account() -> None:
    from kazsocial.modules.runtime.services.poller import _BUSY_S, Poller

    async def polled(host_poll, *, busy_before: bool = False) -> tuple[float, bool]:
        finished: list[tuple[float, bool]] = []

        async def finish(ctx, account_id, token, delay, failed):
            finished.append((delay, failed))

        host = SimpleNamespace(finish_poll=finish)
        poller = Poller(host, tuple, deadline_s=0.2, pool_limit=3)  # one turn at a time

        async def poll(ctx, account_id, *, database):
            await host_poll(poller, database)

        host.poll = poll
        if busy_before:
            await poller._database.acquire()
        ctx = Context(
            tenant_id=TenantId(new_id()), actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id="made-up-trace",
        )
        task = asyncio.create_task(poller._poll(ctx, "a", "t", 60.0, 3))
        await asyncio.sleep(0.6)
        if poller._database.locked():
            poller._database.release()
        await asyncio.wait_for(task, 5)
        assert not poller._database.locked()
        return finished[0]

    async def one_turn(poller, database):
        async with database:
            pass

    async def busy_after_the_platform(poller, database):
        async with database:
            pass
        await poller._database.acquire()  # someone else has the only turn now
        async with database:
            pass

    async def slow_platform(poller, database):
        async with database:
            pass
        await asyncio.sleep(3600)

    async def slow_database(poller, database):
        async with database:
            await asyncio.sleep(3600)

    async def body() -> None:
        assert await polled(one_turn) == (60.0, False)
        # Never asked: again soon. Asked already: at its network's own pace.
        assert await polled(one_turn, busy_before=True) == (_BUSY_S, False)
        assert await polled(busy_after_the_platform) == (60.0, False)
        # What is slow in the poll itself is still a failure, with a longer wait.
        for slow in (slow_platform, slow_database):
            delay, failed = await polled(slow)
            assert failed and delay == 60.0 * 2 ** 4

    asyncio.run(body())


def test_no_more_accounts_are_claimed_while_too_many_polls_run() -> None:
    from kazsocial.modules.runtime.services.poller import MAX_POLLS, Poller

    async def body() -> None:
        host = SimpleNamespace(claimed=0)

        async def active(ctx):
            return True

        async def claim(ctx, networks, lease_s, limit):
            host.claimed += 1
            return (), None

        host.organisation_active, host.claim_polls = active, claim
        poller = Poller(host, tuple)
        poller._polls = {("t", str(n)): None for n in range(MAX_POLLS)}
        ctx = SimpleNamespace(tenant_id="t")
        await poller._claim("t", ctx, {"x.network": 60.0})
        assert host.claimed == 0
        poller._polls.popitem()
        await poller._claim("t", ctx, {"x.network": 60.0})
        assert host.claimed == 1

    asyncio.run(body())
