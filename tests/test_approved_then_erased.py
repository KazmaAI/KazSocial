"""An approved draft whose source was then erased ends refused, and staff hear why."""

from __future__ import annotations

import pytest

import test_runtime_repair as repair
import test_send_records as records
import test_text_survival as survival
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _opted_out(ready, world, case) -> None:
    await ready.migrator.execute(
        f"update conv_people set tags = array['never_reply'] where id = '{case['person']}'")


async def _expired(ready, world, case) -> None:
    await ready.migrator.execute(
        "update conv_interactions set text_expires_at = now() - interval '1 second' "
        f"where id = '{case['interaction']}'")
    await world.store.clear_expired_private_text(world.ctx)


async def _deleted_post(ready, world, case) -> None:
    await survival._tombstone(ready, "content", "post-erase")


async def _deleted_person(ready, world, case) -> None:
    await survival._tombstone(ready, "person", "person-erase")


@pytest.mark.parametrize(
    "erase", [_opted_out, _expired, _deleted_post, _deleted_person],
    ids=["opt-out", "expiry", "content-deleted", "person-deleted"],
)
def test_an_approved_reply_whose_source_was_erased_is_refused(ready, erase) -> None:
    async def scenario() -> None:
        world, case = await survival._case(ready, private=erase is _expired)
        world.channel.press(f"approve:{case['card']}")
        await world.desk.receive(world.ctx, {}, b"{}")
        before = await ready.migrator.fetch_text(
            "select count(*)::text from domain_events where event_type = 'flows.run_refused'")
        await erase(ready, world, case)
        for _ in range(3):
            await ready.migrator.execute(
                "update domain_events set next_attempt_at = null where status = 'pending'")
            await repair._work(world.ctx, world.host, world.flows)

        assert world.sender.sent == []
        assert await repair._run_state(ready, case["run"]) in ("", "refused")
        told = await records._told(ready, case, "flows.run_refused")
        assert len(told) == 1, told
        assert "erased" in told[0] and "مُحي" in told[0]

    run(scenario())
