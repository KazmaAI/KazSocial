"""Round 5, intake: what a second or a stale writer must not undo, on Postgres."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import test_gap_events as events
import test_inbound_events as inbound
from kazmax.kernel.ids import new_id
from kazmax.modules.conversations.ports import (
    AccountStatus,
    Publication,
    PublicationId,
    PublicationState,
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
        assert found.display_name == "Desk"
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
