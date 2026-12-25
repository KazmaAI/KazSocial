"""A queued send about a draft loses its words with the draft, for every cause."""

from __future__ import annotations

import pytest

from kazsocial.kernel.ids import new_id

import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (ready is the fixture)
from test_text_survival import _QUOTE, _case, _hold, _release, _tombstone


async def _queued(ready, world, case, status: str = "pending") -> str:
    send = str(new_id())
    await ready.migrator.execute(
        "insert into channel_outbox (id, tenant_id, connection_id, external_chat_id, payload, "
        "idempotency_key, approval_request_id) values "
        f"('{send}', '{repair._RESUME_TENANT}', '{world.connection}', 'chat', "
        f"jsonb_build_object('type', 'card', 'body', '{_QUOTE}'), 'k-{send}', "
        f"'{case['request']}')")
    if status != "pending":
        await ready.migrator.execute(
            f"update channel_outbox set status = '{status}' where id = '{send}'")
    return send


async def _row(ready, send: str) -> str:
    return await ready.migrator.fetch_text(
        f"select status || ' ' || payload::text from channel_outbox where id = '{send}'")


async def _cause(ready, case, cause: str) -> None:
    if cause == "deleted":
        await _tombstone(ready, "content", "post-erase")
    elif cause == "removed":
        await ready.migrator.execute(f"delete from conv_people where id = '{case['person']}'")
    elif cause == "expired":
        await ready.migrator.execute(
            "update conv_drafts set source_erased_at = now(), source_erased_cause = 'expired' "
            f"where id = '{case['draft']}'")
    elif cause == "opt_out":
        await ready.migrator.execute(
            f"update conv_people set tags = array['never_reply'] where id = '{case['person']}'")
    else:
        await ready.migrator.fetch_text(
            f"select done::text from kazsocial_erase_on_request("
            f"'{repair._RESUME_TENANT}', '{case['person']}')")


@pytest.mark.parametrize("cause", ["deleted", "removed", "expired", "opt_out", "requested"])
def test_a_waiting_send_is_ended_and_emptied(ready, cause: str) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        send = await _queued(ready, world, case)
        await _cause(ready, case, cause)
        assert await _row(ready, send) == "failed {}"

    run(body())


def test_a_hold_keeps_the_words_and_still_ends_the_send(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        send = await _queued(ready, world, case)
        hold = await _hold(ready, "'drafts', 'chat_messages', 'private_messages'")
        await _cause(ready, case, "opt_out")
        row = await _row(ready, send)
        assert row.startswith("failed ") and _QUOTE in row
        await _release(ready, hold)

    run(body())


@pytest.mark.parametrize("outcome", ["sent", "failed", "unknown", "pending"])
def test_a_send_being_made_is_emptied_when_it_settles(ready, outcome: str) -> None:
    async def body() -> None:
        world, case = await _case(ready)
        send = await _queued(ready, world, case, "sending")
        await _cause(ready, case, "expired")
        assert _QUOTE in await _row(ready, send)
        extra = ", external_id = 'm-1'" if outcome == "sent" else ""
        await ready.migrator.execute(
            f"update channel_outbox set status = '{outcome}'{extra} where id = '{send}'")
        ended = "failed" if outcome == "pending" else outcome
        assert await _row(ready, send) == f"{ended} {{}}"
        if outcome == "sent":
            assert await ready.migrator.fetch_text(
                "select coalesce(body, '') from channel_messages "
                "where external_message_id = 'm-1'") == ""
            assert await ready.migrator.fetch_text(
                "select count(*)::text from channel_card_cleanups "
                "where external_message_id = 'm-1'") == "1"

    run(body())


def test_a_send_stored_after_the_words_went_holds_none(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready)
        await _cause(ready, case, "expired")
        assert await _row(ready, await _queued(ready, world, case)) == "failed {}"

    run(body())


def test_the_governor_is_told_who_wrote_into_a_draft(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready)
        asked = (
            f"select kazsocial_draft_wrote('{repair._RESUME_TENANT}', '{case['draft']}', "
            f"'{world.member}')::text")
        direct = (
            "select exists (select 1 from conv_draft_versions "
            f"where draft_id = '{case['draft']}' and written_by = '{world.member}' "
            "and not by_agent)::text")
        for by_agent in ("true", "false"):
            await ready.migrator.execute(
                f"update conv_draft_versions set written_by = '{world.member}', "
                f"by_agent = {by_agent} where draft_id = '{case['draft']}'")
            assert await ready.migrator.fetch_text(asked) == (
                await ready.migrator.fetch_text(direct))

    run(body())
