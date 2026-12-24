"""An account's interactions are listed in pages, newest first, without gone words."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import test_inbound_events as inbound
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.paging import PageRequest
from test_runtime_repair import ready, run  # noqa: F401

_ALL = frozenset()


def _at(minutes: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=60 - minutes)


async def _page(world, limit: int = 50, cursor: str | None = None, kinds=_ALL, account=None):
    return await world.store.interactions(
        world.ctx, account or world.account.id, PageRequest(cursor=cursor, limit=limit), kinds)


async def _ids(world, **how) -> list[str]:
    return [item.external_id for item in (await _page(world, **how)).items]


def test_newest_first_in_pages_of_one_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        same = _at(2)
        await inbound._deliver(
            world, inbound._message("old", at=_at(1)), inbound._message("twin-a", at=same),
            inbound._message("twin-b", at=same), inbound._message("new", at=_at(3)),
            inbound._message("reply", at=_at(4), kind="conversations.public_reply"))
        everything = await _ids(world)
        assert everything[:2] == ["reply", "new"] and everything[-1] == "old"
        assert set(everything[2:4]) == {"twin-a", "twin-b"}

        walked, cursor = [], None
        while True:
            found = await _page(world, limit=2, cursor=cursor)
            assert len(found.items) <= 2
            walked += [item.external_id for item in found.items]
            cursor = found.next_cursor
            if cursor is None:
                break
        assert walked == everything

        assert await _ids(world, kinds=frozenset({"conversations.public_reply"})) == ["reply"]
        other = await inbound._account(world.ctx, world.store, "other")
        assert await _ids(world, account=other.id) == []
        assert (await _page(world, limit=0)).items[0].external_id == "reply"  # at least one
        with pytest.raises(ConfigError):
            await _page(world, cursor="not a cursor")

        # Another organisation that knows the account's id finds nothing in it.
        # One platform id in two organisations, as an upgrade can leave it.
        await ready.migrator.execute("delete from conv_account_holders")
        stranger = await inbound._world(ready)
        assert await _ids(stranger, account=world.account.id) == []
        assert await stranger.store.interaction_by_external_id(
            stranger.ctx, world.account.id, "new") is None

    run(body())


def test_one_message_is_found_by_the_platforms_id(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await inbound._deliver(world, inbound._message("m1"))
        find = world.store.interaction_by_external_id
        found = await find(world.ctx, world.account.id, "m1")
        assert found.external_id == "m1" and found.text == "hello"
        assert await find(world.ctx, world.account.id, "m2") is None
        other = await inbound._account(world.ctx, world.store, "other")
        assert await find(world.ctx, other.id, "m1") is None
        # An id too long to store is found by what it was stored as.
        long = "x" * 5000
        await inbound._deliver(world, inbound._message(long))
        kept = await find(world.ctx, world.account.id, long)
        assert kept.external_id.startswith("unreadable:") and kept.text == ""

    run(body())


@pytest.mark.parametrize("read", ["list", "one"])
def test_erased_and_expired_words_are_not_returned(ready, read) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await inbound._deliver(world, inbound._message("gone"), inbound._message("lapsed"))
        await inbound._deliver(world, inbound._unsend("gone"))
        await ready.migrator.execute(
            "update conv_interactions set visibility = 'private', "
            "text_expires_at = now() - interval '1 second' "
            f"where {inbound._where(world, 'lapsed')}")
        if read == "list":
            texts = {item.external_id: item.text for item in (await _page(world)).items}
        else:
            texts = {}
            for name in ("gone", "lapsed"):
                texts[name] = (await world.store.interaction_by_external_id(
                    world.ctx, world.account.id, name)).text
        assert texts == {"gone": "", "lapsed": ""}
        assert await inbound._stored_text(ready, world, "lapsed") == "|false"

    run(body())
