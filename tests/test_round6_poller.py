"""Round 6, the poller: findings 15, 16, 17, 18 and 21 (docs/progress-round6-poller.md)."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest

from test_gaps_receive import _Polled, _polled_org, _runtime, _until
from test_module_profile_path import starter  # noqa: F401 - the fixture
from test_private_approval import ready, run  # noqa: F401 - the module fixture

# -- 15: never more than MAX_POLLS, and a turn for each organisation -----------


class _Crowd:
    """A host whose every organisation has more due accounts than the worker may poll."""

    def __init__(self) -> None:
        self.running: dict[str, int] = {}
        self.most = 0
        self._registry = SimpleNamespace(polled=lambda: {"x.network": 60.0})

    async def organisation_active(self, ctx):
        await asyncio.sleep(0.02)
        return True

    async def claim_polls(self, ctx, networks, lease_s, limit=20):
        await asyncio.sleep(0.02)  # other organisations claim meanwhile
        return tuple((uuid4(), "x.network", uuid4(), 0) for _ in range(min(limit, 20))), 0.0

    async def poll(self, ctx, account_id, *, database):
        key = str(ctx.tenant_id)
        self.running[key] = self.running.get(key, 0) + 1
        self.most = max(self.most, sum(self.running.values()))
        await asyncio.sleep(3600)

    async def finish_poll(self, ctx, account_id, token, delay, failed):
        pass


def _ctx(name: str):
    return SimpleNamespace(tenant_id=name, trace_id="poll", workspace_id=None)


def test_the_limit_holds_while_organisations_claim_at_once() -> None:
    from kazsocial.modules.runtime.services.poller import MAX_POLLS, Poller

    async def body() -> None:
        host = _Crowd()
        orgs = [_ctx(f"org-{n}") for n in range(6)]
        poller = Poller(host, lambda: orgs)
        poller.start()
        try:
            await asyncio.sleep(2.0)
            assert host.most <= MAX_POLLS
            assert sum(host.running.values()) == MAX_POLLS
            assert set(host.running) == {ctx.tenant_id for ctx in orgs}, host.running
        finally:
            await poller.stop()

    asyncio.run(body())


def test_one_busy_organisation_leaves_places_for_another() -> None:
    from kazsocial.modules.runtime.services.poller import MAX_POLLS, Poller

    async def body() -> None:
        host = _Crowd()
        orgs = [_ctx("busy"), _ctx("late")]
        served = [orgs[0]]
        host.claim_late = False
        claim = host.claim_polls

        async def claimed(ctx, networks, lease_s, limit=20):
            if ctx.tenant_id == "late" and not host.claim_late:
                return (), 0.1  # nothing due yet
            return await claim(ctx, networks, lease_s, limit)

        host.claim_polls = claimed
        served.append(orgs[1])
        poller = Poller(host, lambda: served)
        poller.start()
        try:
            await asyncio.sleep(2.0)
            assert 0 < host.running["busy"] < MAX_POLLS
            host.claim_late = True
            await asyncio.sleep(2.0)
            assert host.running.get("late", 0) > 0, host.running
            assert host.most <= MAX_POLLS
        finally:
            await poller.stop()

    asyncio.run(body())


# -- 16: an adapter's own database work keeps the polling share ----------------


def test_an_adapters_own_database_work_stays_in_the_polling_share(ready) -> None:  # noqa: F811
    async def body() -> None:
        inside, most, done = 0, 0, 0

        class _Counting(_Polled):
            async def fetch_new(self, ctx, account_id, cursor):
                nonlocal done

                async def work(session):
                    nonlocal inside, most
                    inside += 1
                    most = max(most, inside)
                    try:
                        await session.fetch_value("select pg_sleep(0.4)")
                    finally:
                        inside -= 1

                await ready.app.transaction(ctx, work)
                done += 1
                return await super().fetch_new(ctx, account_id, cursor)

        adapter = _Counting()
        orgs = [await _polled_org(ready, adapter, f"r6-share-{n}") for n in range(12)]
        runtime = _runtime(ready, adapter)
        await runtime.start()
        try:
            async def all_done() -> bool:
                return done >= len(orgs)

            await _until(all_done, 60)
        finally:
            await runtime.stop()
        assert 1 <= most <= max(1, runtime.database.pool_limit // 3), most

    run(body())


async def _one_turn_poll(host_poll, *, deadline_s: float):
    """One poll with a single turn at the database. Returns what was recorded."""
    from kazsocial.modules.runtime.services.poller import Poller

    finished: list[tuple[float, bool]] = []

    async def finish(ctx, account_id, token, delay, failed):
        finished.append((delay, failed))

    host = SimpleNamespace(finish_poll=finish)
    poller = Poller(host, tuple, deadline_s=deadline_s, pool_limit=3)

    async def poll(ctx, account_id, *, database):
        await host_poll(poller, database)

    host.poll = poll
    task = asyncio.create_task(poller._poll(
        SimpleNamespace(tenant_id="org", trace_id="poll", workspace_id=None),
        "a", "t", 60.0, 3))
    done, _ = await asyncio.wait({task}, timeout=deadline_s + 2.0)
    if not done and poller._database.locked():
        poller._database.release()  # the other poll ends: the result can be recorded
    await asyncio.wait_for(task, 20)
    assert not poller._database.locked()
    return finished[0]


def test_an_adapter_transaction_inside_a_held_turn_does_not_deadlock(ready) -> None:  # noqa: F811
    async def body() -> None:
        ctx = (await _polled_org(ready, _Polled(), "r6-nest")).ctx
        ran: list[str] = []

        async def said(session):
            await session.fetch_value("select 1")
            ran.append("one")

        async def outer(session):
            # A child of a poll that already holds a turn takes no second one.
            await asyncio.create_task(ready.app.transaction(ctx, said))

        async def nested(poller, database):
            async with database:
                await ready.app.transaction(ctx, said)
            await ready.app.transaction(ctx, outer)
            await asyncio.gather(*(ready.app.transaction(ctx, said) for _ in range(3)))

        assert await _one_turn_poll(nested, deadline_s=20.0) == (60.0, False)
        assert len(ran) == 5

    run(body())


def test_an_adapter_queuing_for_the_database_is_not_a_failure(ready) -> None:  # noqa: F811
    async def body() -> None:
        ctx = (await _polled_org(ready, _Polled(), "r6-queue")).ctx
        ran: list[str] = []

        async def said(session):
            ran.append("ran")

        async def queued(poller, database):
            async with database:
                pass
            await poller._database.acquire()  # another poll has the only turn
            await ready.app.transaction(ctx, said)

        assert await _one_turn_poll(queued, deadline_s=2.0) == (60.0, False)
        assert ran == []

    run(body())


# -- 17: the platform's minimum interval survives a lost final write -----------


def test_a_lost_final_write_keeps_the_networks_interval(ready) -> None:  # noqa: F811
    async def body() -> None:
        adapter = _Polled()
        adapter.POLL_INTERVAL_S = 900
        org = await _polled_org(ready, adapter, "r6-lost")
        runtime = _runtime(ready, adapter)
        lost: list[object] = []

        async def finish(*args):
            lost.append(args)
            raise ConnectionError("made up")

        runtime.host.finish_poll = finish
        await runtime.start()
        try:
            async def asked() -> bool:
                return bool(lost)

            await _until(asked, 30)
        finally:
            await runtime.stop()
        seconds = await ready.migrator.fetch_text(
            "select extract(epoch from next_poll_at - clock_timestamp())::int::text "
            f"from conv_poll_schedule where account_id = '{org.account.id}'")
        assert int(seconds) > 800, seconds
        assert adapter.count(org.account) == 1

    run(body())


def test_a_stopped_poll_that_never_asked_runs_again_soon() -> None:
    from kazsocial.modules.runtime.services.poller import _BUSY_S, Poller

    async def body() -> None:
        finished: list[tuple[float, bool]] = []

        async def finish(ctx, account_id, token, delay, failed):
            finished.append((delay, failed))

        async def poll(ctx, account_id, *, database):
            async with database:
                pass

        poller = Poller(SimpleNamespace(finish_poll=finish, poll=poll), tuple, pool_limit=3)
        await poller._database.acquire()
        task = asyncio.create_task(poller._poll(
            SimpleNamespace(tenant_id="org", trace_id="poll", workspace_id=None),
            "a", "t", 900.0, 0))
        await asyncio.sleep(0.2)
        task.cancel()  # the worker stops
        await asyncio.sleep(0.2)
        poller._database.release()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        assert finished == [(_BUSY_S, False)]

    asyncio.run(body())


# -- 18: one bad interval ------------------------------------------------------

_BAD = ["often", "900", float("nan"), float("inf"), -1, True, 86401, [900]]
_BAD_IDS = ["a-word", "text", "nan", "infinite", "negative", "a-bool", "too-long", "a-list"]


@pytest.mark.parametrize("bad", _BAD, ids=_BAD_IDS)
def test_one_bad_interval_stops_no_other_network(bad) -> None:
    from kazsocial.modules.runtime.services.registry import AdapterRegistry

    async def fetch_new(ctx, account_id, cursor):
        return None

    networks = {
        "a.network": SimpleNamespace(POLL_INTERVAL_S=bad, fetch_new=fetch_new),
        "b.network": SimpleNamespace(POLL_INTERVAL_S=900, fetch_new=fetch_new),
    }
    registry = AdapterRegistry(networks, {}, {}, {})
    assert registry.polled() == {"b.network": 900.0}


def _starter_network(starter):  # noqa: F811
    from kazsocial.modules.conversations.ports import NetworkPort
    from kazsocial.testing.support import adapter_subclasses

    (cls,) = adapter_subclasses(starter.module, NetworkPort)
    return cls


@pytest.mark.parametrize("bad", ["often", float("nan"), -1], ids=["a-word", "nan", "negative"])
def test_the_module_check_and_start_refuse_a_bad_interval(
    starter, monkeypatch, bad,  # noqa: F811
) -> None:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.registry import build_registries
    from kazsocial.modules.runtime.services.registry import build_registry
    from kazsocial.testing.network import problems

    monkeypatch.setattr(_starter_network(starter), "POLL_INTERVAL_S", bad, raising=False)
    found = problems(starter.module, starter.installed)
    (shown,) = [item for item in found if getattr(item, "code", "") == "poll_interval"]
    assert shown.ar and "POLL_INTERVAL_S" in str(shown)
    with pytest.raises(ConfigError) as caught:
        build_registry(starter.installed, build_registries(starter.installed))
    assert caught.value.code == "poll_interval"
    said = caught.value.safe_message
    assert "POLL_INTERVAL_S" in said and any("\u0600" <= char <= "\u06ff" for char in said)


def test_a_right_interval_passes_the_check(starter, monkeypatch) -> None:  # noqa: F811
    from kazsocial.testing.network import problems

    monkeypatch.setattr(_starter_network(starter), "POLL_INTERVAL_S", 900, raising=False)
    found = problems(starter.module, starter.installed)
    assert not [item for item in found if getattr(item, "code", "") == "poll_interval"]


# -- 21: the Bluesky example keeps no copy of a reply's words ------------------


def test_the_bluesky_example_keeps_no_copy_of_the_words() -> None:
    from test_small_debts import _Http, _Limits, _permit

    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    written: list[tuple[str, tuple]] = []

    class _Session:
        async def execute(self, sql, params=()):
            written.append((sql, tuple(params)))
            return 1

        async def fetch_one(self, sql, params=()):
            written.append((sql, tuple(params)))
            return {"used": 1, "limit_now": None}

        async def fetch_value(self, sql, params=()):
            return None

    class _Database:
        def transaction(self, ctx, work):
            async def done():
                async with nullcontext():
                    return await work(_Session())

            return done()

    ctx = SimpleNamespace(tenant_id=uuid4())
    account = uuid4()
    adapter = BlueskyNetwork({
        "http": _Http(), "base_url": "http://127.0.0.1", "allow_private": True,
        "database": _Database(), "settings": _Limits({
            "bluesky.write.points_per_hour": 5000,
            "bluesky.write.points_per_day": 35000,
            "bluesky.api.requests_per_5_min": 3000,
        }),
    })
    words = "a person's quoted words"
    content = SimpleNamespace(text=words, extras={})
    asyncio.run(adapter.reply(ctx, _permit(ctx, account), account, "note-1", content))
    assert any("bluesky_notes" in sql for sql, _ in written)
    assert not [params for _, params in written if words in params]
