"""Round 9, the inlet (docs/progress-round9-inlet.md).

One webhook address serves one organisation and one platform, with any number of
that platform's accounts. One organisation holds a platform account. What a
platform dates before this organisation connected the account gets no automatic
work. No account's wait is another's, and housekeeping that hangs. Every
platform here is made up.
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
import test_runtime_repair as repair
from kazsocial import composition
from kazsocial.composition import build_runtime
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, Visibility,
)
from kazsocial.modules.conversations.services.private import PrivateTextService
from kazsocial.modules.runtime.services import host as intake
from kazsocial.modules.runtime.services import webhooks, worker
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.registry import AdapterRegistry, content_max_age
from test_round7_inlet import _Shared, _items, _org, _said, _texts
from test_runtime_composition import _needs
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

#: Far longer than anything here takes: what has not ended by then is hanging.
_HANGS_S = 90


class _Named(_Shared):
    """The sender has a handle and a name; a message may answer a post or be an edit."""

    async def receive(self, headers, body):
        del headers
        return self.named(tuple(
            inbound._message(
                item["id"], account=item["account"], person=item.get("person", "p1"),
                text=item.get("text", "my words"), handle="their-handle",
                display_name="Their Name",
                **({"kind": item["kind"]} if "kind" in item else {}),
                **({"in_reply_to_external_id": item["answers"]} if "answers" in item else {}),
                **({"edited_at": datetime.now(timezone.utc),
                    "edit_external_id": item["edit_id"]} if "edit_id" in item else {}),
            )
            for item in json.loads(body)
        ))


async def _hang(*args, **kwargs):
    await asyncio.Event().wait()


async def _people(ready, world) -> str:
    return str(await ready.migrator.fetch_text(
        "select coalesce(string_agg(external_user_id || '/' || handle || '/' || display_name "
        "|| '/' || array_to_string(tags, '+'), ',' order by external_user_id, account_id), '') "
        f"from conv_people where tenant_id = '{world.ctx.tenant_id}'"))


async def _count(ready, table: str, world) -> int:
    return int(await ready.migrator.fetch_text(
        f"select count(*)::text from {table} where tenant_id = '{world.ctx.tenant_id}'"))


async def _address_of(ready, *ends, adapter=None):
    """One organisation's accounts, named by *ends*, on one address, and a sender."""
    label = uuid4().hex[:8]
    names = [f"{label}-{end}" for end in ends]
    world = await _org(ready, *names, adapter=adapter)
    key = await hook._address(world, *names)

    async def post(*items: dict):
        return await hook._post(world, key, _items(*items), "app-secret")

    return SimpleNamespace(world=world, key=key, names=names, post=post)


async def _unreadable(ready, world, name: str) -> None:
    await ready.migrator.execute(
        f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
        f"where id = '{world.accounts[name].id}'")


async def _connect(store, ctx, external: str, network: str = "x.network", **more):
    now = datetime.now(timezone.utc)
    return await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(ctx.workspace_id),
        network=NetworkId(network), external_id=external, handle="made-up",
        status=AccountStatus.CONNECTED, connected_at=now, **more))


async def _disconnect(store, ctx, account_id) -> None:
    account = await store.get_account(ctx, account_id)
    await store.save_account(ctx, replace(account, status=AccountStatus.DISCONNECTED))


# -- one organisation holds a platform account --------------------------------


def test_a_second_organisation_is_refused_an_account_that_is_held(ready) -> None:  # noqa: F811
    async def body() -> None:
        held = f"held-{uuid4().hex}"
        ctx, store = await inbound._org(ready)
        other_ctx, other = await inbound._org(ready)
        mine = await _connect(store, ctx, held)
        with pytest.raises(PolicyRefused) as refused:
            await _connect(other, other_ctx, held)
        said = str(refused.value)
        assert "already connected" in said and "متصل" in said
        assert str(ctx.tenant_id) not in said and held not in said
        # Disconnecting releases it, and the one that left is refused in turn.
        await _disconnect(store, ctx, mine)
        await _connect(other, other_ctx, held)
        with pytest.raises(PolicyRefused):
            await _connect(store, ctx, held)

    run(body())


@pytest.mark.parametrize("blank", ["", "   "], ids=["empty", "spaces"])
def test_an_account_without_a_platform_id_is_refused_at_connect(ready, blank) -> None:  # noqa: F811
    async def body() -> None:
        ctx, store = await inbound._org(ready)
        with pytest.raises(PolicyRefused):
            await _connect(store, ctx, blank)

    run(body())


# -- one address, one organisation, one platform ------------------------------


def test_no_second_organisation_or_platform_joins_an_address(ready) -> None:  # noqa: F811
    async def body() -> None:
        mine = await _address_of(ready, "one", "two")
        theirs = await _org(ready, "theirs")
        with pytest.raises(PolicyRefused) as other_organisation:
            await theirs.host.join_webhook(theirs.ctx, theirs.accounts["theirs"].id, mine.key)
        elsewhere = await _connect(
            mine.world.store, mine.world.ctx, f"wa-{uuid4().hex}", "whatsapp.network")
        with pytest.raises(PolicyRefused) as other_platform:
            await mine.world.host.join_webhook(mine.world.ctx, elsewhere, mine.key)
        for refused in (other_organisation, other_platform):
            said = str(refused.value)
            assert "does not serve" in said and "لا يخدم" in said
            assert str(mine.world.ctx.tenant_id) not in said

    run(body())


# -- a report that names an account --------------------------------------------


@pytest.mark.parametrize("off", [False, True], ids=["connected", "disconnected"])
def test_a_report_for_an_account_that_cannot_be_checked_is_asked_again(
    ready, off,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        a, b = at.names
        if off:
            await _disconnect(at.world.store, at.world.ctx, at.world.accounts[a].id)
        await _unreadable(ready, at.world, a)
        for item in (
            _said(a, "m1"),
            _said(a, "m2", text="stop"),
            _said(a, "m3", edit_id="e1", text="other words"),
        ):
            assert (await at.post(item)).status == 503, item["id"]
        reply = await at.post(_said(a, "m4"), _said(b, "m5"))
        assert (reply.status, reply.taken) == (503, 1)
        assert await _texts(ready, at.world) == "m5=my words"

    run(body())


# -- a report that names no account -------------------------------------------


def test_an_unnamed_report_is_stored_where_the_address_has_one_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "only")
        reply = await at.post({"account": "", "id": "m1"})
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 0)
        assert await _texts(ready, at.world) == "m1=my words"

    run(body())


def test_an_unnamed_message_at_several_accounts_is_stored_by_nobody_and_said(
    ready, caplog,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        caplog.set_level(logging.WARNING)
        reply = await at.post({"account": "", "id": "m1"})
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await _texts(ready, at.world) == ""
        assert await _people(ready, at.world) == ""
        assert "an address per account" in caplog.text

    run(body())


def test_an_unnamed_request_to_stop_is_recorded_for_each_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        reply = await at.post(
            {"account": "", "id": "m1", "text": "stop", "edit_id": "e9"})
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await _texts(ready, at.world) == ""
        # The platform's id and the request: no word, handle, name or edit id.
        assert await _people(ready, at.world) == "p1/p1//never_reply,p1/p1//never_reply"
        assert await _count(ready, "conv_edit_ids", at.world) == 0

    run(body())


def test_an_unnamed_early_stop_under_a_post_is_kept_for_when_the_post_is_known(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        reply = await at.post({
            "account": "", "id": "m1", "text": "stop",
            "kind": "conversations.public_reply", "answers": "not-yet-recorded"})
        assert reply.status == 200
        assert await _count(ready, "conv_opt_out_reports", at.world) == 2
        assert await _texts(ready, at.world) == ""

    run(body())


# -- a suspended organisation --------------------------------------------------


@pytest.mark.parametrize("what", ["deletion", "stop", "edit"])
def test_each_withdrawal_alone_reaches_a_suspended_organisation(ready, what) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", adapter=_Named)
        (name,) = at.names
        assert (await at.post(_said(name, "m1"))).taken == 1
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{at.world.ctx.tenant_id}'")
        # A message alone is refused, as before, and nothing of it is kept.
        assert (await at.post(_said(name, "m2"))).status == 401
        item = {
            "deletion": _said(name, "m1", kind="made.unsend", text=""),
            "stop": _said(name, "m3", text="stop"),
            "edit": _said(name, "m1", edit_id="e1", text="other words"),
        }[what]
        reply = await at.post(item)
        assert (reply.status, reply.taken) == (200, 1)
        if what == "stop":
            assert (await _people(ready, at.world)).endswith("/never_reply")
            assert await _texts(ready, at.world) == "m1=my words"
        else:
            assert await _texts(ready, at.world) == "m1="

    run(body())


# -- written before this organisation connected the account -------------------


async def _work(ready, world, external: str) -> str:
    return await inbound._work_status(ready, world, external)


def test_an_older_message_is_stored_and_gets_no_automatic_work(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        before = datetime(2019, 1, 1, tzinfo=timezone.utc)
        await inbound._deliver(world, inbound._message("old", at=before))
        assert await inbound._stored_text(ready, world, "old") == "hello|false"
        assert await _work(ready, world, "old") == "cancelled"
        # Nor does an edit of it queue any.
        await inbound._deliver(world, inbound._message(
            "old", at=before, text="new words", edited_at=datetime.now(timezone.utc)))
        assert await _work(ready, world, "old") == "cancelled"
        await inbound._deliver(world, inbound._message("new"))
        assert await _work(ready, world, "new") == "pending"
        await inbound._drain(world)
        assert len(world.flows.ran) == 1

    run(body())


def test_a_delivery_repeated_to_the_next_holder_is_not_answered_twice(ready) -> None:  # noqa: F811
    async def body() -> None:
        held = f"moves-{uuid4().hex}"
        worlds = []
        sent = None
        for _ in range(2):
            ctx, store = await inbound._org(ready)
            account = await _connect(store, ctx, held)
            adapter, flows = inbound._Net(), repair._Flows()
            adapter.names["acct"] = held
            world = SimpleNamespace(
                ctx=ctx, store=store, adapter=adapter, flows=flows,
                account=await store.get_account(ctx, account),
                host=Host(inbound._Routes(adapter, "webhook"), store, flows))
            sent = sent or inbound._message("m1")
            await inbound._deliver(world, sent)
            await inbound._drain(world)
            await _disconnect(store, ctx, account)
            worlds.append(world)
        first, second = worlds
        assert (len(first.flows.ran), len(second.flows.ran)) == (1, 0)
        assert await _work(ready, second, "m1") == "cancelled"

    run(body())


# -- the database's own statement deadline ------------------------------------


def test_a_runtime_transaction_has_a_statement_deadline(ready) -> None:  # noqa: F811
    async def body() -> None:
        ctx, _store = await inbound._org(ready)

        async def work(session):
            return await session.fetch_value("select current_setting('statement_timeout')", ())

        assert await ready.app.transaction(ctx, work) == "30s"

    run(body())


# -- each account in its own time ---------------------------------------------


async def _until(ready, sql: str, wanted: str) -> None:
    async def poll() -> None:
        while await ready.migrator.fetch_text(sql) != wanted:
            await asyncio.sleep(0.2)

    await asyncio.wait_for(poll(), _HANGS_S)


def test_a_stalled_verification_takes_no_other_accounts_time(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, b = at.names
        verified = at.world.host._verified
        release, other = asyncio.Event(), asyncio.Event()

        async def stalled(ctx, account, *args, **kwargs):
            if account.handle == a:
                await release.wait()
            else:
                other.set()
            return await verified(ctx, account, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_VERIFY_WAIT_S", 600.0)
        monkeypatch.setattr(at.world.host, "_verified", stalled)
        posting = asyncio.ensure_future(at.post(_said(b, "m2")))
        try:
            await asyncio.wait_for(other.wait(), _HANGS_S)
            assert not posting.done()
        finally:
            release.set()
        reply = await asyncio.wait_for(posting, _HANGS_S)
        assert (reply.status, reply.taken) == (200, 1)

    run(body())


def test_an_account_is_stored_while_another_still_waits(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, b = at.names
        take = at.world.host._take
        release = asyncio.Event()

        async def waits(ctx, account, *args, **kwargs):
            if account.handle == a:
                await release.wait()
            return await take(ctx, account, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_ACCOUNT_WAIT_S", 600.0, raising=False)
        monkeypatch.setattr(at.world.host, "_take", waits)
        posting = asyncio.ensure_future(at.post(_said(a, "m1"), _said(b, "m2")))
        try:
            await _until(ready, (
                "select count(*)::text from conv_interactions "
                f"where tenant_id = '{at.world.ctx.tenant_id}'"), "1")
            assert not posting.done()
        finally:
            release.set()
        reply = await asyncio.wait_for(posting, _HANGS_S)
        assert (reply.status, reply.taken) == (200, 2)

    run(body())


def test_what_was_stored_is_counted_when_another_account_times_out(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, b = at.names
        take = at.world.host._take

        async def stalled(ctx, account, *args, **kwargs):
            if account.handle == a:
                await _hang()
            return await take(ctx, account, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_ACCOUNT_WAIT_S", 15.0, raising=False)
        monkeypatch.setattr(at.world.host, "_take", stalled)
        reply = await asyncio.wait_for(at.post(_said(a, "m1"), _said(b, "m2")), _HANGS_S)
        assert (reply.status, reply.taken) == (503, 1)

    run(body())


def test_a_proved_challenge_waits_for_no_other_accounts_end(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, _b = at.names
        operational = at.world.host._operational
        release = asyncio.Event()

        async def slow_to_cancel(ctx, account, **kwargs):
            if account.handle == a:
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    await release.wait()
                    raise
            return await operational(ctx, account, **kwargs)

        monkeypatch.setattr(webhooks, "_VERIFY_WAIT_S", 600.0)
        monkeypatch.setattr(at.world.host, "_operational", slow_to_cancel)
        asking = asyncio.ensure_future(at.world.host.receive_webhook(
            at.key, "GET", {"challenge": "echo-me"}, {}, b""))
        try:
            done, _ = await asyncio.wait({asking}, timeout=_HANGS_S)
            assert done, "the answer waited for the account that had not ended"
            assert (asking.result().status, asking.result().body) == (200, b"echo-me")
        finally:
            release.set()
            await asyncio.wait({asking})

    run(body())


def test_an_adapter_that_does_not_finish_reading_is_asked_again(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a")
        monkeypatch.setattr(webhooks, "_ADAPTER_WAIT_S", 0.5, raising=False)
        monkeypatch.setattr(at.world.adapter, "receive", _hang)
        reply = await asyncio.wait_for(at.post(_said(at.names[0], "m1")), _HANGS_S)
        assert reply.status == 503

    run(body())


def test_an_answer_that_does_not_come_keeps_the_count_of_what_was_stored(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a")
        monkeypatch.setattr(webhooks, "_ADAPTER_WAIT_S", 15.0, raising=False)
        monkeypatch.setattr(at.world.adapter, "answer_delivery", _hang, raising=False)
        reply = await asyncio.wait_for(at.post(_said(at.names[0], "m1")), _HANGS_S)
        assert (reply.status, reply.taken) == (503, 1)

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
