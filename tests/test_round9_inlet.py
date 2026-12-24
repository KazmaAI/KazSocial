"""Round 9, the inlet (docs/progress-round9-inlet.md).

One organisation holds a platform account, a report goes to its holder, what
names no account is stored by nobody at a shared URL, what people withdraw
reaches a suspended organisation, no account's wait is another's, and
housekeeping that hangs. Every platform here is made up.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

import test_gap_webhook as hook
import test_inbound_events as inbound
from kazsocial import composition
from kazsocial.composition import build_runtime
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import AccountStatus
from kazsocial.modules.conversations.services.private import PrivateTextService
from kazsocial.modules.runtime.services import host as intake
from kazsocial.modules.runtime.services import webhooks, worker
from kazsocial.modules.runtime.services.registry import AdapterRegistry, content_max_age
from test_round7_inlet import _Shared, _items, _org, _said, _shared, _texts, _two_organisations
from test_runtime_composition import _needs
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

#: Far longer than anything here takes: what has not ended by then is hanging.
_HANGS_S = 90


class _Named(_Shared):
    """The sender has a handle and a name, and a message may be an edit."""

    async def receive(self, headers, body):
        del headers
        return tuple(
            inbound._message(
                item["id"], account=item["account"], person=item.get("person", "p1"),
                text=item.get("text", "my words"), handle="their-handle",
                display_name="Their Name",
                **({"edited_at": datetime.now(timezone.utc),
                    "edit_external_id": item["edit_id"]} if "edit_id" in item else {}),
            )
            for item in json.loads(body)
        )


async def _people(ready, world) -> str:
    return str(await ready.migrator.fetch_text(
        "select coalesce(string_agg(external_user_id || '/' || handle || '/' || display_name "
        "|| '/' || array_to_string(tags, '+'), ',' order by external_user_id), '') "
        f"from conv_people where tenant_id = '{world.ctx.tenant_id}'"))


async def _hang(*args, **kwargs):
    await asyncio.Event().wait()


# -- one organisation holds a platform account --------------------------------


async def _status(world, name: str, status: AccountStatus) -> None:
    # A later connection time: an earlier copy of an account cannot connect it again.
    await world.store.save_account(world.ctx, replace(
        world.accounts[name], status=status, connected_at=datetime.now(timezone.utc)))


async def _count(ready, table: str, world) -> int:
    return int(await ready.migrator.fetch_text(
        f"select count(*)::text from {table} where tenant_id = '{world.ctx.tenant_id}'"))


def test_a_second_organisation_is_refused_an_account_that_is_held(ready) -> None:  # noqa: F811
    async def body() -> None:
        first = await _org(ready, "r9-one")
        with pytest.raises(PolicyRefused) as refused:
            await _org(ready, "r9-one")
        said = str(refused.value)
        assert "already connected" in said and "متصل" in said
        assert str(first.ctx.tenant_id) not in said
        assert await ready.migrator.fetch_text(
            "select count(*)::text from conv_accounts where external_id = 'r9-one'") == "1"
        # Disconnecting releases it, and the one that left is refused in turn.
        await _status(first, "r9-one", AccountStatus.DISCONNECTED)
        await _org(ready, "r9-one")
        with pytest.raises(PolicyRefused):
            await _status(first, "r9-one", AccountStatus.CONNECTED)

    run(body())


def test_two_that_held_an_account_before_the_rule_get_no_claim(
    ready, caplog,  # noqa: F811
) -> None:
    async def body() -> None:
        first = await _org(ready, "r9-old")
        await ready.migrator.execute("delete from conv_account_holders")
        second = await _org(ready, "r9-old")
        keys = [await hook._address(first, "r9-old"), await hook._address(second, "r9-old")]
        # As the upgrade finds them: connected, and no claim yet.
        await ready.migrator.execute("delete from conv_account_holders")
        await ready.migrator.execute("select kazsocial_adopt_account_holders()")
        before = await first.store.contested_accounts()
        assert before >= 1
        caplog.set_level(logging.WARNING)
        sent = _items(_said("r9-old", "m1"), _said("r9-old", "m2", text="stop", person="p2"))
        reply = await _shared(first, keys, sent)
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 2)
        for world in (first, second):
            assert await _texts(ready, world) == ""
            assert await _people(ready, world) == ""
        assert "two organisations connected" in caplog.text
        with pytest.raises(PolicyRefused):
            await _org(ready, "r9-old")
        await _status(second, "r9-old", AccountStatus.DISCONNECTED)
        assert await first.store.contested_accounts() == before - 1
        assert (await _shared(first, keys, _items(_said("r9-old", "m3")))).taken == 1
        assert await _texts(ready, first) == "m3=my words"
        assert await _texts(ready, second) == ""

    run(body())


def test_an_address_that_cannot_be_looked_at_holds_back_only_what_may_be_its(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        first, _second, keys = await _two_organisations(ready, "r9-lost")
        routes = first.host._routes
        resolve = routes.resolve
        other = webhooks._digest(keys[1]).hex()

        async def lost(kind, key):
            if key == other:
                raise OSError("made up")
            return await resolve(kind, key)

        monkeypatch.setattr(routes, "resolve", lost)
        mine = await _shared(first, keys, _items(_said("r9-lost-a", "m1")))
        assert (mine.status, mine.taken) == (200, 1)
        theirs = await _shared(first, keys, _items(_said("r9-lost-b", "m2")))
        assert theirs.status == 503
        assert await _texts(ready, first) == "m1=my words"

    run(body())


# -- a report that names no account -------------------------------------------


@pytest.mark.parametrize("how", ["suspended", "closed"])
def test_an_unnamed_message_is_stored_by_nobody_at_a_shared_url(
    ready, how,  # noqa: F811
) -> None:
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, f"r9-{how}")
        if how == "suspended":
            await ready.migrator.execute(
                f"update tenants set status = 'suspended' where id = '{second.ctx.tenant_id}'")
        else:
            await second.host.close_webhook(second.ctx, second.accounts[f"r9-{how}-b"].id)
        reply = await _shared(first, keys, _items(
            {"account": "", "id": "m1"}, _said(f"r9-{how}-a", "m2")))
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 1)
        assert await _texts(ready, first) == "m2=my words"
        assert await _texts(ready, second) == ""

    run(body())


async def _pair(ready, label: str, adapter=None):
    first = await _org(ready, f"{label}-a", adapter=adapter)
    second = await _org(ready, f"{label}-b")
    keys = [await hook._address(first, f"{label}-a"), await hook._address(second, f"{label}-b")]
    return first, second, keys


def test_an_unnamed_request_to_stop_reaches_every_account_that_verified(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _pair(ready, "r9-stop", _Named)
        reply = await _shared(first, keys, _items({"account": "", "id": "m1", "text": "stop"}))
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        for world in (first, second):
            assert await _texts(ready, world) == ""
            # The platform's id and the request: no word, handle or name.
            assert await _people(ready, world) == "p1/p1//never_reply"

    run(body())


def test_an_organisations_own_word_learns_nothing_from_an_unnamed_message(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _pair(ready, "r9-word")
        await first.store.add_opt_out_words(first.ctx, ("banana",))
        reply = await _shared(first, keys, _items({"account": "", "id": "m1", "text": "banana"}))
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await _people(ready, first) == "" == await _people(ready, second)

    run(body())


def test_an_unnamed_edit_leaves_no_edit_id(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _pair(ready, "r9-edit", _Named)
        reply = await _shared(first, keys, _items(
            {"account": "", "id": "m1", "text": "stop", "edit_id": "e9"}))
        assert reply.status == 200
        for world in (first, second):
            assert await _count(ready, "conv_edit_ids", world) == 0
            assert (await _people(ready, world)).endswith("/never_reply")

    run(body())


def test_an_unnamed_request_to_stop_is_kept_while_a_secret_is_unreadable(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "r9-wait")
        await ready.migrator.execute(
            f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
            f"where tenant_id = '{second.ctx.tenant_id}'")
        reply = await _shared(first, keys, _items({"account": "", "id": "m1", "text": "stop"}))
        assert (reply.status, reply.taken) == (503, 0)
        assert await _texts(ready, first) == ""
        assert (await _people(ready, first)).endswith("/never_reply")

    run(body())


# -- a suspended organisation --------------------------------------------------


@pytest.mark.parametrize("where", ["shared", "single"])
def test_what_people_withdraw_reaches_a_suspended_organisation(ready, where) -> None:  # noqa: F811
    async def body() -> None:
        name = f"r9-gone-{where}"
        world = await _org(ready, name)
        key = await hook._address(world, name)

        async def send(*items):
            sent = _items(*items)
            if where == "single":
                return await hook._post(world, key, sent, "app-secret")
            return await _shared(world, [key], sent)

        assert (await send(_said(name, "m1"))).taken == 1
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{world.ctx.tenant_id}'")
        # A message alone is refused, as before.
        assert (await send(_said(name, "m2"))).status == 401
        reply = await send(
            _said(name, "m1", kind="made.unsend", text=""),
            _said(name, "m3", text="stop", person="p2"),
            _said(name, "m4", person="p3"),
        )
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 2)
        assert await _texts(ready, world) == "m1="
        assert "p2/p2//never_reply" in await _people(ready, world)
        # It still holds the account.
        with pytest.raises(PolicyRefused):
            await _org(ready, name)

    run(body())


# -- each account in its own time ---------------------------------------------


async def _two_of_one(ready, label: str):
    world = await _org(ready, f"{label}-a", f"{label}-b")
    return world, await hook._address(world, f"{label}-a", f"{label}-b")


async def _until(ready, sql: str, wanted: str) -> None:
    async def poll() -> None:
        while await ready.migrator.fetch_text(sql) != wanted:
            await asyncio.sleep(0.2)

    await asyncio.wait_for(poll(), _HANGS_S)


def test_a_stalled_verification_takes_no_other_accounts_time(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world, key = await _two_of_one(ready, "r9-verify")
        verified = world.host._verified

        async def stalled(ctx, account, *args, **kwargs):
            if account.external_id == "r9-verify-a":
                await _hang()
            return await verified(ctx, account, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_VERIFY_WAIT_S", 15.0)
        monkeypatch.setattr(world.host, "_verified", stalled)
        reply = await asyncio.wait_for(
            _shared(world, [key], _items(_said("r9-verify-b", "m2"))), _HANGS_S)
        assert (reply.status, reply.taken) == (200, 1)
        assert await _texts(ready, world) == "m2=my words"

    run(body())


def test_an_account_is_stored_while_another_still_waits(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world, key = await _two_of_one(ready, "r9-store")
        take = world.host._take
        release = asyncio.Event()

        async def waits(ctx, account, *args, **kwargs):
            if account.external_id == "r9-store-a":
                await release.wait()
            return await take(ctx, account, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_STORE_WAIT_S", 600.0)
        monkeypatch.setattr(world.host, "_take", waits)
        sent = _items(_said("r9-store-a", "m1"), _said("r9-store-b", "m2"))
        posting = asyncio.ensure_future(_shared(world, [key], sent))
        await _until(ready, (
            "select count(*)::text from conv_interactions "
            f"where tenant_id = '{world.ctx.tenant_id}'"), "1")
        assert not posting.done()
        release.set()
        reply = await asyncio.wait_for(posting, _HANGS_S)
        assert (reply.status, reply.taken) == (200, 2)

    run(body())


def test_what_was_stored_is_counted_when_another_account_times_out(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        world, key = await _two_of_one(ready, "r9-count")
        take = world.host._take

        async def stalled(ctx, account, *args, **kwargs):
            if account.external_id == "r9-count-a":
                await _hang()
            return await take(ctx, account, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_STORE_WAIT_S", 15.0)
        monkeypatch.setattr(world.host, "_take", stalled)
        sent = _items(_said("r9-count-a", "m1"), _said("r9-count-b", "m2"))
        reply = await asyncio.wait_for(_shared(world, [key], sent), _HANGS_S)
        assert (reply.status, reply.taken) == (503, 1)

    run(body())


def test_a_waiting_request_to_stop_holds_up_no_deletion(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world, key = await _two_of_one(ready, "r9-beside")
        record = world.store.record_stop
        release = asyncio.Event()

        async def waits(*args):
            await release.wait()
            return await record(*args)

        monkeypatch.setattr(webhooks, "_STORE_WAIT_S", 600.0)
        monkeypatch.setattr(world.store, "record_stop", waits)
        sent = _items(
            {"account": "", "id": "s1", "text": "stop", "person": "p2"},
            {"account": "", "id": "m1", "kind": "made.unsend", "text": ""},
        )
        posting = asyncio.ensure_future(_shared(world, [key], sent))
        await _until(ready, (
            "select count(*)::text from conv_network_deletions "
            f"where tenant_id = '{world.ctx.tenant_id}'"), "2")
        assert not posting.done()
        release.set()
        assert (await asyncio.wait_for(posting, _HANGS_S)).status == 200
        assert (await _people(ready, world)).count("never_reply") == 2

    run(body())


def test_a_proved_challenge_is_answered_at_once(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        first, _second, keys = await _two_organisations(ready, "r9-ask")
        routes = first.host._routes
        resolve = routes.resolve
        other = webhooks._digest(keys[1]).hex()

        async def stalled(kind, key):
            if key == other:
                await _hang()
            return await resolve(kind, key)

        monkeypatch.setattr(webhooks, "_VERIFY_WAIT_S", 600.0)
        monkeypatch.setattr(routes, "resolve", stalled)
        reply = await asyncio.wait_for(first.host.receive_shared_webhook(
            keys, "GET", {"challenge": "echo-me"}, {}, b""), _HANGS_S)
        assert (reply.status, reply.body) == (200, b"echo-me")

    run(body())


def test_an_adapter_that_does_not_finish_reading_is_asked_again(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world = await _org(ready, "r9-read")
        key = await hook._address(world, "r9-read")
        monkeypatch.setattr(webhooks, "_ADAPTER_WAIT_S", 0.5, raising=False)
        monkeypatch.setattr(world.adapter, "receive", _hang)
        reply = await asyncio.wait_for(
            hook._post(world, key, _items(_said("r9-read", "m1")), "app-secret"), _HANGS_S)
        assert reply.status == 503

    run(body())


def test_a_limit_under_a_second_is_a_limit() -> None:
    half = timedelta(milliseconds=500)
    assert content_max_age(SimpleNamespace(CONTENT_MAX_AGE=half)) == half


# -- 11: housekeeping that hangs or fails --------------------------------------


@pytest.mark.parametrize("how", ["hangs", "fails"])
def test_one_network_never_keeps_the_next_from_its_content_limit(monkeypatch, how) -> None:
    cleared: list[str] = []

    class _Registry:
        def content_limits(self):
            return {"made.first": timedelta(days=1), "made.second": timedelta(days=1)}

    class _Store:
        async def clear_content_older_than(self, ctx, network, age):
            if network == "made.first":
                if how == "fails":
                    raise RuntimeError("made up")
                await _hang()
            cleared.append(network)
            return 1

    async def body() -> None:
        monkeypatch.setattr(intake, "CLEARING_TIMEOUT_S", 0.5, raising=False)
        host = intake.Host(_Registry(), _Store(), None)
        ctx = Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")
        for _ in range(2):
            with pytest.raises((RuntimeError, TimeoutError)):
                await asyncio.wait_for(host.apply_content_limits(ctx), _HANGS_S)
        assert cleared == ["made.second", "made.second"]

    run(body())


def test_hanging_clearings_leave_every_network_its_time(monkeypatch) -> None:
    ran: list[str] = []

    async def hanging(self, ctx):
        await _hang()

    async def erased(self, ctx):
        ran.append("erase")
        return 0

    async def stuck(self, ctx, network, age):
        ran.append(network)
        await _hang()

    async def body() -> None:
        monkeypatch.setattr(intake, "CLEARING_TIMEOUT_S", 0.5)
        monkeypatch.setattr(composition, "_CANCEL_GRACE_S", 0.0, raising=False)
        # Shorter than the parts take: only the composition's own sum lets them all run.
        monkeypatch.setattr(worker, "_HOUSEKEEPING_TIMEOUT_S", 0.6)
        monkeypatch.setattr(AdapterRegistry, "content_limits", lambda self: {
            f"made.{n}": timedelta(days=1) for n in ("first", "second", "third")})
        monkeypatch.setattr(PrivateTextService, "clear_expired_private_text", hanging)
        monkeypatch.setattr(intake.Host, "erase_due", erased)
        monkeypatch.setattr(PostgresConversationStore, "clear_content_older_than", stuck)
        runtime = build_runtime(_needs())
        ctx = Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")
        state = worker._Housekeeping()
        await asyncio.wait_for(runtime.worker._housekeep(ctx, state), _HANGS_S)
        assert ran == ["erase", "made.first", "made.second", "made.third"]
        assert state.failures == 1

    run(body())
