"""The gaps the outside modules found on the receiving side (docs/progress-gaps-receive.md)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import test_gap_events as events
import test_inbound_events as inbound
from kazmax.modules.conversations.ports import EventEffect, Visibility
from test_private_approval import ready, run  # noqa: F401  (the module fixture)


class _Net(events._Net):
    """The made-up adapter, with a kind for an account deleted on the network."""

    @property
    def EVENT_EFFECTS(self):  # noqa: N802
        return {**events._Net.EVENT_EFFECTS.fget(self), "made.gone": EventEffect.DELETES_PERSON}


async def _world(ready, mode: str = "webhook"):
    world = await events._world(ready, mode)
    world.adapter = world.host._registry.adapter = _Net()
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
    from kazmax.kernel.ids import new_id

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
        assert await _rows(ready, world, _PEOPLE.replace("{who}", "p1")) == "p1:ann:Ann:never_reply"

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
