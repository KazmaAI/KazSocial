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

import test_gap_events as events
import test_gap_webhook as hook
import test_inbound_events as inbound
import test_runtime_repair as repair
from kazsocial import composition
from kazsocial.composition import build_runtime
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
from kazsocial.modules.conversations.adapters import store_sql
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, EventEffect, NetworkId,
    PublicationState, Visibility,
)
from kazsocial.modules.conversations.services.private import PrivateTextService
from kazsocial.modules.runtime.services import host as intake
from kazsocial.modules.runtime.services import webhooks, worker
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.registry import AdapterRegistry, content_max_age
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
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
                **({"withdrawals_only": True} if item.get("only") else {}),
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
        assert "needs an address per account" in caplog.text

    run(body())


def test_an_unnamed_request_to_stop_is_recorded_for_each_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        reply = await at.post({"account": "", "id": "m1", "text": "stop"})
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await _texts(ready, at.world) == ""
        # The platform's id and the request: no word, handle or name.
        assert await _people(ready, at.world) == "p1/p1//never_reply,p1/p1//never_reply"

    run(body())


def test_a_message_only_seen_is_read_for_its_request_to_stop_alone(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", adapter=_Named)
        name = at.names[0]
        reply = await at.post(
            {"account": name, "id": "m1", "text": "stop", "only": True},
            {"account": name, "id": "m2", "text": "their words", "person": "p2", "only": True},
            {"account": name, "id": "m3", "text": "for us", "person": "p3"})
        assert (reply.status, reply.taken, reply.dropped) == (200, 3, 0)
        assert await _texts(ready, at.world) == "m3=for us"
        assert await _count(ready, "conv_intake_work", at.world) == 1
        people = await _people(ready, at.world)
        # The platform's id and the request alone: no handle or name.
        assert people == "p1/p1//never_reply,p3/their-handle/Their Name/"

    run(body())


def test_an_unnamed_early_stop_under_a_post_is_kept_for_when_the_post_is_known(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        a = at.names[0]
        post = await events._publication(SimpleNamespace(
            store=at.world.store, ctx=at.world.ctx, account=at.world.accounts[a]), None)
        reply = await at.post({
            "account": "", "id": "m1", "text": "stop",
            "kind": "conversations.public_reply", "answers": "not-yet-recorded"})
        assert reply.status == 200
        assert await _count(ready, "conv_opt_out_reports", at.world) == 2
        assert await _texts(ready, at.world) == ""
        await at.world.store.set_publication_state(
            at.world.ctx, post, PublicationState.PUBLISHED, "not-yet-recorded", "")
        assert await ready.migrator.fetch_text(
            "select array_to_string(tags, '+') from conv_people "
            f"where account_id = '{at.world.accounts[a].id}'") == "never_reply"

    run(body())


# -- an edit that names no account ---------------------------------------------


def _unnamed_edit(external: str, *, person: str = "p1", text: str = "other words",
                  edit: str = "e1") -> dict:
    return {"account": "", "id": external, "edit_id": edit, "person": person, "text": text}


async def _work_of(ready, world, external: str) -> str:
    return await ready.migrator.fetch_text(
        "select coalesce(string_agg(w.status, ',' order by w.status), '') from conv_intake_work w "
        "join conv_interactions i on i.id = w.interaction_id "
        f"where i.tenant_id = '{world.ctx.tenant_id}' and i.external_id = '{external}'")


def test_an_unnamed_edit_withdraws_its_authors_words_and_stores_none(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        a, b = at.names
        assert (await at.post(_said(a, "m1"), _said(b, "m2"))).taken == 2
        # Another person's edit of the same id withdraws nothing.
        await at.post(_unnamed_edit("m1", person="p2", edit="e0"))
        assert await _texts(ready, at.world) == "m1=my words,m2=my words"
        reply = await at.post(_unnamed_edit("m1"))
        assert (reply.status, reply.taken) == (200, 0)
        assert await _texts(ready, at.world) == "m1=,m2=my words"
        assert await _work_of(ready, at.world, "m1") == "cancelled"
        assert await _work_of(ready, at.world, "m2") == "pending"

    run(body())


def test_an_unnamed_edit_is_asked_again_when_an_account_cannot_be_checked(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        a, b = at.names
        await at.post(_said(a, "m1"))
        await _unreadable(ready, at.world, b)
        assert (await at.post(_unnamed_edit("m1"))).status == 503
        assert await _texts(ready, at.world) == "m1="

    run(body())


@pytest.mark.parametrize("later", ["original", "older-edit"])
def test_words_withdrawn_before_they_arrived_are_not_stored(ready, later) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        old = datetime.now(timezone.utc) - timedelta(minutes=5)
        newer = datetime.now(timezone.utc)
        await world.store.honour_reports(world.ctx, world.account.id, (inbound._message(
            "m1", account=world.account.external_id, text="", edited_at=newer),))
        await inbound._deliver(world, inbound._message(
            "m1", at=old, text="withdrawn words",
            **({"edited_at": newer - timedelta(seconds=1)} if later == "older-edit" else {})))
        assert await inbound._stored_text(ready, world, "m1") == "|false"
        assert await inbound._work_status(ready, world, "m1") == "cancelled"
        # A still newer edit is stored and answered as any edit is.
        await inbound._deliver(world, inbound._message(
            "m1", at=old, text="new words", edited_at=newer + timedelta(seconds=1)))
        assert await inbound._stored_text(ready, world, "m1") == "new words|false"
        assert await inbound._work_status(ready, world, "m1") == "pending"

    run(body())


def test_another_persons_early_edit_withholds_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await world.store.honour_reports(world.ctx, world.account.id, (inbound._message(
            "m1", account=world.account.external_id, text="", person="someone-else",
            edited_at=datetime.now(timezone.utc)),))
        await inbound._deliver(world, inbound._message("m1", at=datetime.now(timezone.utc)
                                                       - timedelta(minutes=5)))
        assert await inbound._stored_text(ready, world, "m1") == "hello|false"

    run(body())


# -- an address that has served more than one account --------------------------


def test_an_address_once_shared_stores_no_unnamed_message_until_it_is_fresh(
    ready, caplog,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, b = at.names
        await at.world.host.close_webhook(at.world.ctx, at.world.accounts[b].id)
        caplog.set_level(logging.WARNING)
        reply = await at.post({"account": "", "id": "m1"})
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert "needs an address per account" in caplog.text
        assert await _texts(ready, at.world) == ""
        fresh = await hook._address(at.world, a)
        reply = await hook._post(
            at.world, fresh, _items({"account": "", "id": "m2"}), "app-secret")
        assert (reply.status, reply.taken) == (200, 1)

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


def test_an_unnamed_stop_counts_for_a_suspended_organisation(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b", adapter=_Named)
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{at.world.ctx.tenant_id}'")
        reply = await at.post({"account": "", "id": "m1", "text": "stop"})
        assert (reply.status, reply.taken) == (200, 2)
        # A public "stop" addressed to nobody changes nothing and counts nothing.
        reply = await at.post({
            "account": at.names[0], "id": "m2", "text": "stop", "person": "p9",
            "kind": "conversations.public_reply"})
        assert (reply.status, reply.taken) == (401, 0)

    run(body())


class _Failing(_Shared):
    @property
    def EVENT_EFFECTS(self):  # noqa: N802
        return {**super().EVENT_EFFECTS, "made.failed": EventEffect.DELIVERY_FAILED}


def test_a_suspended_organisation_takes_no_failed_delivery_report(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", adapter=_Failing)
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{at.world.ctx.tenant_id}'")
        reply = await at.post(_said(at.names[0], "out-1", kind="made.failed", text=""))
        assert (reply.status, reply.taken) == (401, 0)
        assert await _count(ready, "conv_delivery_reports", at.world) == 0

    run(body())


def test_stops_in_opposite_orders_do_not_deadlock(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)

        def stop(person: str):
            return replace(inbound._message(
                f"s-{person}-{uuid4().hex[:6]}", account=world.account.external_id,
                person=person, text="stop"), visibility=Visibility.PRIVATE)

        names = [f"p{uuid4().hex[:6]}" for _ in range(6)]
        first, second = (tuple(stop(name) for name in order) for order in (names, names[::-1]))
        looked, release = asyncio.Event(), asyncio.Event()
        plain = store_sql._record_opt_outs

        async def slow(session, ctx, account_id, reports, private_kinds, author, person_of):
            async def found(report):
                person = await person_of(report)
                if not looked.is_set():
                    looked.set()
                    await release.wait()
                return person

            return await plain(
                session, ctx, account_id, reports, private_kinds, author, found)

        monkeypatch.setattr(store_sql, "_record_opt_outs", slow)
        one = asyncio.create_task(world.store.honour_reports(world.ctx, world.account.id, first))
        await asyncio.wait_for(looked.wait(), _HANGS_S)
        two = asyncio.create_task(world.store.honour_reports(world.ctx, world.account.id, second))
        # The second is held at its locks while the first is half way through its people.
        await _until(ready, (
            "select (count(*) > 0)::text from pg_stat_activity "
            "where datname = current_database() and wait_event_type = 'Lock' "
            "and query like '%pg_advisory_xact_lock%'"), "true")
        release.set()
        await asyncio.wait_for(asyncio.gather(one, two), _HANGS_S)
        assert (await _people(ready, world)).count("never_reply") == 6

    run(body())


# -- written before this organisation connected the account -------------------


def test_the_first_connection_time_starts_when_the_account_is_connected(ready) -> None:  # noqa: F811
    async def body() -> None:
        ctx, store = await inbound._org(ready)
        long_ago = datetime(2019, 1, 1, tzinfo=timezone.utc)
        account = await store.save_account(ctx, ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(ctx.workspace_id),
            network=NetworkId("x.network"), external_id=f"later-{uuid4().hex}", handle="made-up",
            status=AccountStatus.DISCONNECTED, connected_at=long_ago))
        first = ("select count(*)::text from conv_accounts "
                 f"where id = '{account}' and first_connected_at is ")
        assert await ready.migrator.fetch_text(first + "null") == "1"
        stored = await store.get_account(ctx, account)
        await store.save_account(ctx, replace(
            stored, status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc)))
        assert await ready.migrator.fetch_text(
            first + "not null and first_connected_at > '2020-01-01'") == "1"

    run(body())


@pytest.mark.parametrize("blank", ["\t", "\n \t"], ids=["tab", "newline"])
def test_an_id_of_white_space_is_refused(ready, blank) -> None:  # noqa: F811
    async def body() -> None:
        ctx, store = await inbound._org(ready)
        with pytest.raises(PolicyRefused):
            await _connect(store, ctx, blank)

    run(body())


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


#: The limit in force, in milliseconds. 0 is no limit.
_LIMIT = "select setting from pg_settings where name = 'statement_timeout'"


def test_every_runtime_transaction_has_a_statement_deadline(ready) -> None:  # noqa: F811
    async def body() -> None:
        ctx, _store = await inbound._org(ready)

        async def work(session):
            return int(await session.fetch_value(_LIMIT, ()))

        for limit in (
            await ready.app.transaction(ctx, work),
            await ready.app.dispatcher_transaction(work),
        ):
            assert 0 < limit <= 30_000

    run(body())


@pytest.mark.parametrize("role, configured, wanted", [
    ("120s", 7_000, 7_000), ("2s", 7_000, 2_000), ("0", 7_000, 7_000),
], ids=["longer-role", "shorter-role", "no-role-limit"])
def test_the_shorter_of_the_two_limits_wins(ready, role, configured, wanted) -> None:  # noqa: F811
    async def body() -> None:
        ctx, _store = await inbound._org(ready)
        database = PostgresDatabase(
            {**ready.app.config, "pool": {"statement_timeout_ms": configured}})

        async def work(session):
            return int(await session.fetch_value(_LIMIT, ()))

        await ready.migrator.execute(f"alter role kazsocial_app set statement_timeout = '{role}'")
        try:
            assert await database.transaction(ctx, work) == wanted
        finally:
            await ready.migrator.execute("alter role kazsocial_app reset statement_timeout")
            await database.close()

    run(body())


# -- each account in its own time ---------------------------------------------


async def _until(ready, sql: str, wanted: str) -> None:
    async def poll() -> None:
        import psycopg

        # A connection of its own: what it waits for may hold the administrator's.
        async with await psycopg.AsyncConnection.connect(
                ready.vault._values[repair._REF], autocommit=True) as watcher:
            while True:
                row = await (await watcher.execute(sql)).fetchone()
                if str(row[0]) == wanted:
                    return
                await asyncio.sleep(0.2)

    await asyncio.wait_for(poll(), _HANGS_S)


def test_a_stalled_verification_does_not_stop_anothers_from_starting(  # noqa: F811
    ready, monkeypatch,
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, b = at.names
        verified = at.world.host._verified
        release, other = asyncio.Event(), asyncio.Event()

        entered = asyncio.Event()

        async def stalled(ctx, account, *args, **kwargs):
            if account.handle == a:
                entered.set()
                await release.wait()
            else:
                await entered.wait()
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
        release, entered = asyncio.Event(), asyncio.Event()

        async def waits(ctx, account, *args, **kwargs):
            if account.handle == a:
                entered.set()
                await release.wait()
            else:
                # The other is stored only once the first is surely waiting.
                await entered.wait()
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

        # Long enough for the account that is not stalled on any machine.
        monkeypatch.setattr(webhooks, "_ACCOUNT_WAIT_S", 60.0, raising=False)
        monkeypatch.setattr(at.world.host, "_take", stalled)
        reply = await asyncio.wait_for(at.post(_said(a, "m1"), _said(b, "m2")), _HANGS_S)
        assert (reply.status, reply.taken) == (503, 1)

    run(body())


def test_a_proved_challenge_waits_for_no_other_accounts_end(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", "b")
        a, _b = at.names
        operational = at.world.host._operational
        release, entered = asyncio.Event(), asyncio.Event()

        async def slow_to_cancel(ctx, account, **kwargs):
            if account.handle != a:
                # The other is already in the part that does not end when cancelled.
                await entered.wait()
            else:
                entered.set()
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
            await asyncio.wait({asking}, timeout=_HANGS_S)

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
    #: How long each network had before it was cut off.
    had: dict[str, float] = {}

    async def hanging(self, ctx):
        await _hang()

    async def erased(self, ctx):
        ran.append("erase")
        return 0

    async def stuck(self, ctx, network, age):
        ran.append(network)
        began = asyncio.get_running_loop().time()
        try:
            await _hang()
        finally:
            had[network] = asyncio.get_running_loop().time() - began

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
        assert ran == ["made.first", "made.second", "made.third", "erase"]
        assert state.failures == 1
        # The last had its own time too, not what the others left of a shared one.
        assert set(had) == set(ran[:-1]) and all(spent >= 0.4 for spent in had.values()), had

    run(body())
