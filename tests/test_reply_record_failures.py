"""The reply's own record could not be written. What happened on the network does not change."""

from __future__ import annotations

import pytest

import test_private_approval as private
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.storage.ports import CouldNotTell
from test_private_approval import ready, run  # noqa: F401


def _failing_record(world, times: int) -> list:
    """The first *times* writes of the publication's state fail."""
    store, failed = world.flows._conversations, []
    write = store.set_publication_state

    async def failing(*args, **kwargs):
        if len(failed) < times:
            failed.append(args[2])
            raise ConnectionError("no answer")
        return await write(*args, **kwargs)

    store.set_publication_state = failing
    return failed


async def _state(world) -> str:
    return await world.ready.migrator.fetch_text(
        "select string_agg(state, ',' order by created_at) from conv_publications "
        f"where account_id = '{world.account_id}'"
    )


@pytest.mark.parametrize("times, stored", [(1, "published"), (9, "pending")])
def test_a_confirmed_reply_stays_confirmed(ready, times, stored) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, f"record-done-{times}")
        failed = _failing_record(world, times)
        assert (await private._send(world)).outcome is Outcome.DONE
        assert failed and len(world.sender.sent) == 1
        assert await _state(world) == stored

    run(scenario())


def test_an_unread_token_is_still_nothing_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "record-token")
        await private._hold_token(world)
        vault, seen = private._tokens(world)
        vault.fail = True
        _failing_record(world, 9)
        with pytest.raises(CouldNotTell):
            await private._send(world)
        vault.fail = False
        assert (await private._send(world)).outcome is Outcome.DONE
        assert seen == [("ready", "made-up-token")]

    run(scenario())


def test_a_refusal_before_anything_left_is_still_a_refusal(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "record-refused")
        private._tokens(world, then=RefusedBeforeEffect("Too long.", reason="too_long"))
        _failing_record(world, 9)
        assert (await private._send(world)).outcome is Outcome.REFUSED
        assert world.sender.sent == []

    run(scenario())
