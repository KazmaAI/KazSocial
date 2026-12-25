"""Round 5, intake: what a second or a stale writer must not undo, on Postgres."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

import test_gap_events as events
import test_gap_webhook as webhooks
import test_inbound_events as inbound
from kazsocial.kernel.errors import PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    FetchResult,
    IntakeCursor,
    IntakeReceive,
    Interaction,
    InteractionId,
    Publication,
    PublicationId,
    PublicationState,
    SealedReplyToken,
    Visibility,
    is_opt_out,
    is_opt_out_request,
)
from test_private_approval import ready, run  # noqa: F401  (the module fixture)

# -- 3: a whole stored row written back from an earlier read -------------------


async def _person_of(ready, world, external: str = "p1"):
    found = await world.store.find_person(world.ctx, world.account.id, external)
    assert found is not None
    return found


def test_a_stale_person_save_keeps_the_opt_out_and_the_restriction(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, inbound._message("m1"))
        stale = await _person_of(ready, world)
        await inbound._deliver(world, events._private("dm1", "STOP"))
        await ready.migrator.execute(
            f"update conv_people set restricted = true where id = '{stale.id}'")
        await world.store.upsert_person(world.ctx, replace(stale, display_name="New name"))
        now = await _person_of(ready, world)
        assert "never_reply" in now.tags
        assert now.restricted
        # The person was seen since the copy was read, so its name is old.
        assert now.display_name != "New name"
        # A write by hand does not lift either.
        await ready.migrator.execute(
            f"update conv_people set tags = '{{}}', restricted = false where id = '{stale.id}'")
        now = await _person_of(ready, world)
        assert (now.tags, now.restricted) == (("never_reply",), True)

    run(body())


def test_a_stale_person_save_keeps_the_newer_name(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, inbound._message("m1", handle="old", display_name="Old"))
        stale = await _person_of(ready, world)
        await inbound._deliver(world, inbound._message(
            "m2", handle="new", display_name="New",
            at=datetime.now(timezone.utc) + timedelta(seconds=1)))
        await world.store.upsert_person(world.ctx, replace(stale, tags=("press",)))
        now = await _person_of(ready, world)
        assert (now.handle, now.display_name, now.tags) == ("new", "New", ("press",))
        assert now.last_seen > stale.last_seen

    run(body())


def test_a_stale_account_save_does_not_connect_again_or_restore_a_secret(ready) -> None:  # noqa: F811
    async def body() -> None:
        ctx, store = await inbound._org(ready)
        first, second, third = new_id(), new_id(), new_id()
        stale = await inbound._account(ctx, store, webhook_secret_ref=first)
        await store.save_account(ctx, replace(
            stale, status=AccountStatus.DISCONNECTED, webhook_secret_ref=second,
            webhook_challenge_ref=second,
            connected_at=stale.connected_at + timedelta(seconds=1)))
        await store.save_account(ctx, replace(stale, display_name="Desk"))
        found = await store.get_account(ctx, stale.id)
        assert found.status is AccountStatus.DISCONNECTED
        assert (found.webhook_secret_ref, found.webhook_challenge_ref) == (second, second)
        # An older copy renames nothing. A rename of the account as it is does.
        assert found.display_name == stale.display_name
        await store.save_account(ctx, replace(found, display_name="Desk"))
        found = await store.get_account(ctx, stale.id)
        assert (found.status, found.display_name) == (AccountStatus.DISCONNECTED, "Desk")
        # Connecting again is a later connection, as a platform's connect call makes it.
        await store.save_account(ctx, replace(
            stale, webhook_secret_ref=third,
            connected_at=found.connected_at + timedelta(seconds=1)))
        found = await store.get_account(ctx, stale.id)
        assert (found.status, found.webhook_secret_ref) == (AccountStatus.CONNECTED, third)

    run(body())


def test_an_erased_drafts_publication_takes_no_words_back(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, inbound._message("m1"))
        interaction = await world.store.interaction_by_external_id(
            world.ctx, world.account.id, "m1")
        draft = new_id()
        await ready.migrator.execute(
            "insert into conv_drafts (id, tenant_id, account_id, action, in_reply_to_id) values "
            f"('{draft}', '{world.ctx.tenant_id}', '{world.account.id}', 'conversations.reply', "
            f"'{interaction.id}')")
        publication = Publication(
            id=PublicationId(new_id()), account_id=world.account.id,
            action="conversations.reply", state=PublicationState.PENDING,
            created_at=datetime.now(timezone.utc), draft_id=draft)
        await world.store.record_publication(world.ctx, publication)
        await inbound._deliver(world, inbound._unsend("m1"))
        await world.store.set_publication_state(
            world.ctx, publication.id, PublicationState.FAILED, None, "the words that were sent")
        assert await events._found(world, publication.id) == ("failed", "")

    run(body())


# -- 5: an edit that disagrees with the stored message -------------------------


async def _all_text(ready, world) -> str:
    return await ready.migrator.fetch_text(
        "select coalesce(string_agg(visibility || ':' || text, ',' order by external_id), '') "
        f"from conv_interactions where account_id = '{world.account.id}'")


async def _drafted(ready, world, external: str):
    interaction = await world.store.interaction_by_external_id(
        world.ctx, world.account.id, external)
    draft = new_id()
    await ready.migrator.execute(
        "insert into conv_drafts (id, tenant_id, account_id, action, in_reply_to_id) values "
        f"('{draft}', '{world.ctx.tenant_id}', '{world.account.id}', 'conversations.reply', "
        f"'{interaction.id}')")
    return draft


@pytest.mark.parametrize("change", [
    {"visibility": Visibility.PRIVATE, "kind": "conversations.private_message"},
    {"visibility": Visibility.PRIVATE},
    {"kind": "conversations.public_reply"},
], ids=["private-message", "private", "other-kind"])
@pytest.mark.parametrize("mode", ["webhook", "polling"])
def test_an_edit_that_disagrees_clears_the_words_and_stores_none(ready, mode, change) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready, mode)

        async def take(item):
            world.adapter.items = (item,)
            if mode == "webhook":
                await inbound._deliver(world, item)
            else:
                await world.host.poll(world.ctx, world.account.id)

        await take(inbound._message("m1", text="public words"))
        draft = await _drafted(ready, world, "m1")
        await take(replace(events._edit("m1", "my secret address"), **change))
        assert await _all_text(ready, world) == "public:"
        assert await ready.migrator.fetch_text(
            f"select state || '|' || (superseded_at is not null)::text from conv_drafts "
            f"where id = '{draft}'") == "discarded|true"
        assert await ready.migrator.fetch_text(
            "select w.status from conv_intake_work w join conv_interactions i "
            f"on i.id = w.interaction_id where i.account_id = '{world.account.id}'") == "cancelled"
        # An older edit that agrees does not bring words back.
        await take(events._edit(
            "m1", "older words", at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        assert await _all_text(ready, world) == "public:"

    run(body())


def test_a_private_token_is_not_kept_on_a_public_message_of_the_same_id(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, inbound._message("m1", text="public words"))
        now = datetime.now(timezone.utc)
        item = Interaction(
            id=InteractionId(new_id()), account_id=world.account.id,
            network=world.account.network, kind="conversations.private_message",
            external_id="m1", visibility=Visibility.PRIVATE, occurred_at=now, received_at=now,
            text="private words", text_expires_at=now + timedelta(days=1))
        await world.store.advance_intake(
            world.ctx, IntakeCursor(
                id=new_id(), account_id=world.account.id, stream="token",
                receive_via=IntakeReceive.WEBHOOK),
            (item,), reply_tokens=(SealedReplyToken(
                new_id(), item.id, now + timedelta(minutes=5), b"sealed"),))
        assert await _all_text(ready, world) == "public:public words"
        assert await ready.migrator.fetch_text(
            "select count(*)::text from conv_reply_tokens "
            f"where account_id = '{world.account.id}'") == "0"

    run(body())


# -- 7: finishing the old words does not erase the new ones --------------------


def _private_edit(external: str, text: str):
    return replace(events._private(external, text), edited_at=datetime.now(timezone.utc))


@pytest.mark.parametrize("ending", ["done", "refused"])
def test_the_old_workers_cleanup_keeps_the_edited_words(ready, ending) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)

        class Flows:
            seen: list[str] = []

            async def run(self, ctx, interaction_id):
                self.seen.append((await world.store.get_interaction(ctx, interaction_id)).text)
                if len(self.seen) == 1:
                    await inbound._deliver(world, _private_edit("dm1", "new words"))
                    # A flow releases what it has answered or refused.
                    await world.store.release_interaction_text(ctx, interaction_id)
                    if ending == "refused":
                        raise PolicyRefused("No.", policy_id="made.no")

            async def _runs_for_interaction(self, ctx, interaction_id):
                return []

        world.host._flows = flows = Flows()
        await inbound._deliver(world, events._private("dm1", "old words"))
        await inbound._drain(world)
        # The same drain takes the edited work up again and reads the new words.
        assert flows.seen == ["old words", "new words"]
        # Answered now: the temporary text goes, as before.
        assert await _all_text(ready, world) == "private:"

    run(body())


def test_a_release_between_the_edit_and_the_next_claim_keeps_the_new_words(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, events._private("dm1", "old words"))
        claim = await world.store.claim_intake_work(world.ctx, world.account.id, ())
        assert await world.store.finish_intake_work(world.ctx, claim)
        await inbound._deliver(world, _private_edit("dm1", "new words"))
        item = await world.store.interaction_by_external_id(world.ctx, world.account.id, "dm1")
        # An approval of the old words is refused only now.
        await world.store.release_interaction_text(world.ctx, item.id)
        assert await _all_text(ready, world) == "private:new words"

    run(body())


def test_a_worker_that_lost_its_claim_releases_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, events._private("dm1", "words"))
        first = await world.store.claim_intake_work(
            world.ctx, world.account.id, (), lease_s=0.0)
        second = await world.store.claim_intake_work(world.ctx, world.account.id, ())
        assert not await world.store.finish_intake_work(world.ctx, first)
        assert await _all_text(ready, world) == "private:words"
        assert await world.store.finish_intake_work(world.ctx, second)
        assert await _all_text(ready, world) == "private:"

    run(body())


# -- 10: one event of an unregistered kind -------------------------------------


class _Kinds(webhooks._Platform):
    """The made-up platform, each item with its own kind and words."""

    async def receive(self, headers, body):
        del headers
        return self.named(tuple(
            replace(
                inbound._message(
                    item["id"], account=item["account"], person=item["account"],
                    text=item.get("text", "hello"),
                    kind=item.get("kind", "conversations.mention")),
                visibility=Visibility(item.get("visibility", "public")))
            for item in json.loads(body)))


def test_an_unregistered_kind_drops_that_item_only(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await webhooks._platform(ready, ("one", "s1"), ("two", "s1"))
        world.adapter.__class__ = _Kinds
        key = await webhooks._address(world, "one", "two")
        raw = json.dumps([
            {"account": "one", "id": "m1"},
            {"account": "two", "id": "m2", "kind": "made.new_thing"},
            {"account": "two", "id": "m3", "kind": "made.new_dm", "text": "stop",
             "visibility": "private"},
        ]).encode()
        reply = await webhooks._post(world, key, raw, "s1")
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 2)
        assert await webhooks._stored(ready, world, "m1") == 1
        # The dropped private words still stop what they ask to stop.
        assert await ready.migrator.fetch_text(
            "select array_to_string(tags, ',') from conv_people "
            f"where account_id = '{world.accounts['two'].id}'") == "never_reply"

    run(body())


@pytest.mark.parametrize("mode", ["webhook", "polling"])
def test_a_batch_refused_whole_still_honours_its_opt_out(ready, mode) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready, mode)
        world.adapter.items = (
            events._private("dm1", "stop"),
            inbound._message("m2", kind="made.new_thing"),
        )
        with pytest.raises(RefusedBeforeEffect):
            if mode == "webhook":
                await world.host.webhook(world.ctx, world.account.id, {}, b"{}")
            else:
                await world.host.poll(world.ctx, world.account.id)
        assert await events._tags(ready, world) == "never_reply"
        assert await _all_text(ready, world) == ""

    run(body())


# -- 11: joining and closing an address at once --------------------------------


def test_a_join_that_loses_to_a_close_is_refused(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await webhooks._platform(ready, ("one", "s1"), ("two", "s2"))
        first, second = world.accounts["one"].id, world.accounts["two"].id
        key = await world.host.open_webhook(world.ctx, first)
        read = world.store.accounts_at_webhook
        closed = []

        async def then_close(ctx, digest):
            served = await read(ctx, digest)
            if not closed:
                closed.append(True)
                await world.host.close_webhook(world.ctx, first)
            return served

        world.store.accounts_at_webhook = then_close
        with pytest.raises(PolicyRefused):
            await world.host.join_webhook(world.ctx, second, key)
        assert await ready.migrator.fetch_text(
            "select count(webhook_path_hash)::text from conv_accounts "
            f"where tenant_id = '{world.ctx.tenant_id}'") == "0"
        assert await world.routes.list_routes(world.ctx) == []

    run(body())


def test_joins_and_closes_at_once_leave_no_account_without_a_route(ready) -> None:  # noqa: F811
    async def body() -> None:
        names = [f"a{number}" for number in range(6)]
        world = await webhooks._platform(ready, *((name, "s") for name in names))
        for _ in range(5):
            key = await world.host.open_webhook(world.ctx, world.accounts["a0"].id)
            results = await asyncio.gather(
                *(world.host.join_webhook(world.ctx, world.accounts[name].id, key)
                  for name in names[1:]),
                *(world.host.close_webhook(world.ctx, world.accounts[name].id)
                  for name in names[:3]),
                return_exceptions=True)
            # A join may be refused. A database error is a fault, but for the
            # deadlock recorded as open (join against close), which Postgres ends.
            assert [
                error for error in results if isinstance(error, psycopg.Error)
                and not isinstance(error, psycopg.errors.DeadlockDetected)
            ] == []
            assert await ready.migrator.fetch_text(
                "select count(*)::text from conv_accounts a where a.tenant_id = "
                f"'{world.ctx.tenant_id}' and a.webhook_path_hash is not null and not exists ("
                "select 1 from tenant_routes r where r.tenant_id = a.tenant_id and "
                "r.kind = 'network_webhook' and r.key = encode(a.webhook_path_hash, 'hex'))"
            ) == "0"
            for name in names:
                await world.host.close_webhook(world.ctx, world.accounts[name].id)
            assert await world.routes.list_routes(world.ctx) == []

    run(body())


# -- 12: an opt-out fetched while the account is being disabled ----------------


@pytest.mark.parametrize("moment", ["during the fetch", "before the write"])
def test_a_poll_disabled_meanwhile_still_honours_an_opt_out(ready, moment) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready, "polling")
        items = (events._private("dm1", "stop"), inbound._message("m2", person="p2"))

        async def disconnect():
            await ready.migrator.execute(
                f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")

        if moment == "during the fetch":
            async def fetch_new(ctx, account_id, cursor):
                await disconnect()
                return FetchResult(
                    interactions=world.adapter.named(items), cursor="next")

            world.adapter.fetch_new = fetch_new
        else:
            world.adapter.items = items
            advance = world.store.advance_intake

            async def late(*args, **kwargs):
                await disconnect()
                return await advance(*args, **kwargs)

            world.store.advance_intake = late
        if moment == "during the fetch":
            assert await world.host.poll(world.ctx, world.account.id) == 0
        else:
            # The write itself refused it, and still does.
            with pytest.raises(PolicyRefused):
                await world.host.poll(world.ctx, world.account.id)
        assert await events._tags(ready, world) == "never_reply"
        assert await _all_text(ready, world) == ""
        assert await world.store.intake_cursor(world.ctx, world.account.id, "intake") is None

    run(body())


# -- 13: a delivery report has its 30 days -------------------------------------


def test_an_old_delivery_report_marks_nothing_and_is_removed(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, events._failed("late-1"), events._failed("late-2"))
        await ready.migrator.execute(
            "update conv_delivery_reports set reported_at = now() - interval '31 days' "
            f"where account_id = '{world.account.id}'")
        sent = await events._publication(world, "late-1")
        assert await events._found(world, sent) == ("published", "")
        await world.store.clear_expired_private_text(world.ctx)
        assert await ready.migrator.fetch_text(
            "select count(*)::text from conv_delivery_reports "
            f"where account_id = '{world.account.id}'") == "0"

    run(body())


# -- added 1: a body that names no account -------------------------------------


class _Nameless(webhooks._Platform):
    """Items with no account name, as a platform may send them."""

    async def receive(self, headers, body):
        del headers
        return self.named(tuple(
            inbound._message(item["id"], account=item.get("account", ""), person="p1")
            for item in json.loads(body)))


def test_an_item_naming_no_account_is_stored_only_where_one_account_is(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await webhooks._platform(ready, ("one", "s1"), ("two", "s2"))
        world.adapter.__class__ = _Nameless
        key = await webhooks._address(world, "one", "two")
        raw = json.dumps([{"id": "m1"}, {"id": "m2", "account": "one"}]).encode()
        reply = await webhooks._post(world, key, raw, "s2")
        # Two accounts share the address, so the unnamed is nobody's. A filled
        # name keeps today's rule: one's secret did not sign this.
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 2)
        assert await webhooks._stored(ready, world, "m1") == 0
        assert await world.host.webhook(
            world.ctx, world.accounts["one"].id,
            {"x-made": webhooks._signed("s1", b'[{"id":"m3"}]')["X-Made"]},
            b'[{"id":"m3"}]') == 0
        assert await webhooks._stored(ready, world, "m3") == 1

    run(body())


def test_an_item_naming_no_account_is_stored_at_an_address_with_one(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await webhooks._platform(ready, ("one", "s1"))
        world.adapter.__class__ = _Nameless
        key = await webhooks._address(world, "one")
        reply = await webhooks._post(world, key, b'[{"id":"m1"}]', "s1")
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 0)
        assert await webhooks._stored(ready, world, "m1") == 1

    run(body())


def test_an_item_naming_no_account_is_never_guessed(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await webhooks._platform(ready, ("one", "same"), ("two", "same"))
        world.adapter.__class__ = _Nameless
        key = await webhooks._address(world, "one", "two")
        reply = await webhooks._post(world, key, b'[{"id":"m1"}]', "same")
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await webhooks._stored(ready, world, "m1") == 0

    run(body())


# -- added 7: a mark before the word --------------------------------------------


@pytest.mark.parametrize("text", ["/stop", "/stop@some_bot", "...stop", "#unsubscribe", "/إيقاف"])
def test_a_mark_does_not_hide_an_opt_out_word(text) -> None:
    assert is_opt_out_request(text), text


# -- added 11: ordinary speech does not opt out --------------------------------


@pytest.mark.parametrize("text", [
    "STOP", "/stop", "/stop@some_bot", "  ...stop!", '"Unsubscribe" please', "stop.",
    "Stop, please.", "please stop", "cancel, thanks", "Stop sending me messages",
    "stop messaging me", "Unsubscribe me from this list",
    "توقف", "توقف، لا أريد", "إيقاف من فضلك", "إلغاء الاشتراك", "/إيقاف", "الغاء شكرا",
    "من فضلك توقف",
])
def test_these_ask_for_the_messages_to_stop(text) -> None:
    assert is_opt_out_request(text), text


@pytest.mark.parametrize("text", [
    "Cancel my order, please", "Cancel nothing, where is my parcel?", "cancel it",
    "Stop by the shop tomorrow?", "please do not stop", "I want to stop the payment",
    "stopwatch", "please don't cancel",
    "thanks", "please", "لا أريد",
    "إلغاء الطلب من فضلك", "توقف الجهاز عن العمل", "إيقاف البطاقة المفقودة", "ألغاز",
    "إلغاء الاشتراك في الباقة المدفوعة وإعادة المبلغ", "/start", "stop@example.com is mine",
])
def test_these_are_ordinary_customer_sentences(text) -> None:
    assert not is_opt_out_request(text), text


def test_the_organisations_word_still_counts_at_the_start() -> None:
    assert is_opt_out_request("Basta with it", ("basta",))
    assert is_opt_out_request("/basta", ("basta",))


def test_the_floor_on_outgoing_text_is_no_looser() -> None:
    for text in ("cancel my order", "stop by tomorrow", "توقف الجهاز", "unsubscribe"):
        assert is_opt_out(text), text


def test_a_command_opts_out_and_a_cancelled_order_does_not(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(
            world, events._private("a", "Cancel my order, please", person="a"),
            events._private("b", "/stop@some_bot", person="b"))
        assert await events._tags(ready, world, "a") == ""
        assert await events._tags(ready, world, "b") == "never_reply"

    run(body())


# -- added 17: an edit that changes no word ------------------------------------


@pytest.mark.parametrize("taken_in", [True, False])
def test_an_edit_of_the_same_words_supersedes_nothing(ready, taken_in) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, events._private("dm1", "where is my parcel"))
        claim = await world.store.claim_intake_work(world.ctx, world.account.id, ())
        draft = await _drafted(ready, world, "dm1")
        # The card waits; the temporary words are released.
        assert await world.store.finish_intake_work(world.ctx, claim)
        assert await _all_text(ready, world) == "private:"
        if not taken_in:
            await ready.migrator.execute(
                f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await inbound._deliver(world, _private_edit("dm1", "where is my parcel"))
        state = (
            "select d.state || '|' || (d.superseded_at is null)::text || '|' || w.status "
            "|| '|' || i.revision::text from conv_drafts d "
            "join conv_intake_work w on w.interaction_id = d.in_reply_to_id "
            "join conv_interactions i on i.id = d.in_reply_to_id "
            f"where d.id = '{draft}'")
        assert await ready.migrator.fetch_text(state) == "drafting|true|done|0"
        assert await _all_text(ready, world) == "private:"
        assert "parcel" not in await ready.migrator.fetch_text(
            "select encode(text_digest, 'escape') from conv_interactions "
            f"where account_id = '{world.account.id}'")
        await inbound._deliver(world, _private_edit("dm1", "where is my other parcel"))
        assert (await ready.migrator.fetch_text(state)).startswith("discarded|false|")

    run(body())


def test_a_deleted_message_keeps_no_digest(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, inbound._message("m1", text="words"))
        await inbound._deliver(world, inbound._unsend("m1"))
        assert await ready.migrator.fetch_text(
            "select (text_digest is null)::text from conv_interactions "
            f"where account_id = '{world.account.id}'") == "true"

    run(body())


def test_an_opt_out_keeps_no_digest(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, events._private("dm1", "my private words"))
        await inbound._deliver(world, events._private("dm2", "stop"))
        assert await ready.migrator.fetch_text(
            "select bool_and(text_digest is null)::text from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id = 'dm1'") == "true"

    run(body())


def test_an_expired_private_message_keeps_no_digest(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, events._private("dm1", "my private words"))
        claim = await world.store.claim_intake_work(world.ctx, world.account.id, ())
        assert await world.store.finish_intake_work(world.ctx, claim)
        await ready.migrator.execute(
            "update conv_interactions set text_expires_at = now() - interval '1 second' "
            f"where account_id = '{world.account.id}'")
        await world.store.clear_expired_private_text(world.ctx)
        assert await ready.migrator.fetch_text(
            "select (text_digest is null)::text from conv_interactions "
            f"where account_id = '{world.account.id}'") == "true"

    run(body())


# -- follow-up 1: a plain request to stop ---------------------------------------


@pytest.mark.parametrize("text, asks", [
    # The word, then the end or a sentence mark.
    ("stop, I don't want this", True), ("Stop. This is enough", True),
    ("stop! I said", True), ("stop? why do you keep on", True), ("stop; enough", True),
    ("stop: enough", True), ("stop - I am not interested", True), ("stop—enough", True),
    ("stop\nI do not want this", True), ("please stop, I don't want this", True),
    ("توقف، لا أريد هذا", True), ("توقف. كفى", True), ("إيقاف! لا أريد هذا", True),
    ("ايقاف؛ يكفي", True), ("توقف؟ لماذا تستمر", True), ("توقف - لست مهتما", True),
    ("توقف\nلا أريد هذا", True), ("من فضلك توقف، لا أريد هذا", True),
    ("Stop, that is the wrong address", True),
    # The word, then what can only be about contacting the person.
    ("stop contacting me", True), ("stop messaging us today", True),
    ("stop texting this number", True), ("stop writing to me", True),
    ("stop bothering me", True), ("stop spamming", True),
    ("stop sending me these offers", True), ("stop messages to this number", True),
    ("Please stop contacting me", True),
    ("توقف عن مراسلتي", True), ("توقف عن الإرسال", True), ("توقف عن إزعاجي", True),
    ("إيقاف إرسال الرسائل", True), ("توقف عن التواصل معي", True),
    ("من فضلك توقف عن مراسلتي", True),
    # Ordinary speech.
    ("stop by tomorrow", False), ("stop the payment", False),
    ("stop sending my parcel to the old address", False), ("توقف الجهاز", False),
    ("إيقاف البطاقة", False), ("توقف عن العمل منذ أمس", False),
    ("cancel, I changed the order", False), ("إلغاء، الطلب خطأ", False),
    ("please do not stop", False),
])
def test_a_plain_request_to_stop_is_seen(text, asks) -> None:
    assert is_opt_out_request(text) is asks, text


# -- follow-up 2: a message whose thread has the other visibility --------------


def _in_thread(external, thread, visibility, text="hello", person="p1", kind=None):
    kind = kind or (
        "conversations.private_message" if visibility is Visibility.PRIVATE
        else "conversations.mention")
    return replace(
        inbound._message(external, text=text, person=person, kind=kind),
        conversation_external_id=thread, visibility=visibility)


async def _externals(ready, world) -> str:
    return await ready.migrator.fetch_text(
        "select coalesce(string_agg(external_id, ',' order by external_id), '') "
        f"from conv_interactions where account_id = '{world.account.id}'")


@pytest.mark.parametrize("route", ["webhook", "polling"])
@pytest.mark.parametrize("stored", [Visibility.PUBLIC, Visibility.PRIVATE])
def test_a_thread_of_the_other_visibility_refuses_that_item_only(ready, route, stored) -> None:  # noqa: F811
    other = Visibility.PRIVATE if stored is Visibility.PUBLIC else Visibility.PUBLIC

    async def body() -> None:
        world = await events._world(ready, route)

        async def take(*items) -> None:
            if route == "webhook":
                await inbound._deliver(world, *items)
            else:
                world.adapter.items = items
                await world.host.poll(world.ctx, world.account.id)

        await take(_in_thread("m0", "t1", stored))
        await take(
            _in_thread("bad", "t1", other, text="stop", person="p2"),
            _in_thread("m2", "t2", stored, person="p3"))
        assert await _externals(ready, world) == "m0,m2"
        cursor = await world.store.intake_cursor(world.ctx, world.account.id, "intake")
        assert cursor.last_error_code == "thread_visibility"
        assert await ready.migrator.fetch_text(
            "select string_agg(visibility, ',') from conv_threads "
            f"where account_id = '{world.account.id}' and external_id = 't1'") == stored.value
        if other is Visibility.PRIVATE:
            assert await events._tags(ready, world, "p2") == "never_reply"

    run(body())


def test_one_batch_that_disagrees_with_itself_keeps_the_first(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(
            world, _in_thread("a", "t1", Visibility.PUBLIC),
            _in_thread("b", "t1", Visibility.PRIVATE, person="p2"),
            _in_thread("c", "t2", Visibility.PUBLIC, person="p3"))
        assert await _externals(ready, world) == "a,c"

    run(body())


def test_a_private_kind_reported_public_refuses_that_item_only(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(
            world,
            _in_thread("bad", "t1", Visibility.PUBLIC, text="stop", person="p2",
                       kind="conversations.private_message"),
            _in_thread("m2", "t2", Visibility.PUBLIC, person="p3"))
        assert await _externals(ready, world) == "m2"
        assert await events._tags(ready, world, "p2") == "never_reply"

    run(body())


def test_a_webhook_address_counts_the_refused_item(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await webhooks._platform(ready, ("one", "s1"))
        world.adapter.__class__ = _Threaded
        key = await webhooks._address(world, "one")
        await webhooks._post(world, key, b'[{"id":"m0","thread":"t1"}]', "s1")
        reply = await webhooks._post(
            world, key,
            b'[{"id":"bad","thread":"t1","private":1},{"id":"m2","thread":"t2"}]', "s1")
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 1)

    run(body())


class _Threaded(webhooks._Platform):
    async def receive(self, headers, body):
        del headers
        return self.named(tuple(
            replace(_in_thread(
                item["id"], item["thread"],
                Visibility.PRIVATE if item.get("private") else Visibility.PUBLIC),
                external_account_id="one")
            for item in json.loads(body)))


# -- follow-up 3: the digest of words already released -------------------------


async def _digests(ready, world) -> str:
    return await ready.migrator.fetch_text(
        "select string_agg((text = '')::text || ':' || (text_digest is null)::text, ',') "
        f"from conv_interactions where account_id = '{world.account.id}'")


async def _released(ready, world) -> None:
    await inbound._deliver(world, events._private("dm1", "my private words"))
    claim = await world.store.claim_intake_work(world.ctx, world.account.id, ())
    assert await world.store.finish_intake_work(world.ctx, claim)
    assert await _digests(ready, world) == "true:false"


def test_released_then_expired_keeps_no_digest(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await _released(ready, world)
        await ready.migrator.execute(
            "update conv_interactions set text_expires_at = now() - interval '1 second' "
            f"where account_id = '{world.account.id}'")
        await world.store.clear_expired_private_text(world.ctx)
        assert await _digests(ready, world) == "true:true"

    run(body())


def test_consent_withdrawn_after_the_release_keeps_no_digest(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await _released(ready, world)
        consent, tenant = new_id(), world.ctx.tenant_id
        await ready.migrator.execute(
            "update conv_people set subject_key_hash = decode('01020304', 'hex') "
            f"where account_id = '{world.account.id}'")
        await ready.migrator.execute(
            "insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, "
            f"purpose, granted) values ('{consent}', '{tenant}', 'audience_person', "
            "decode('01020304', 'hex'), 'store_private_text', true)")
        await ready.migrator.execute(
            f"update conv_interactions set consent_record_id = '{consent}' "
            f"where account_id = '{world.account.id}'")
        assert await _digests(ready, world) == "true:false"
        await ready.migrator.execute(
            f"update consent_records set withdrawn_at = now() where id = '{consent}'")
        assert await _digests(ready, world) == "true:true"

    run(body())


def test_an_organisation_that_keeps_no_private_text_keeps_no_digest(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await ready.migrator.execute(
            "insert into tenant_settings (id, tenant_id, key, value) values "
            f"('{new_id()}', '{world.ctx.tenant_id}', "
            "'conversations.private_text.max_days', '0') "
            "on conflict (tenant_id, key) do update set value = excluded.value")
        await inbound._deliver(world, events._private("dm1", "my private words"))
        assert await _digests(ready, world) == "true:true"
        await inbound._deliver(world, _private_edit("dm1", "other private words"))
        assert await _digests(ready, world) == "true:true"

    run(body())
