"""A try that could not tell costs a message none of its attempts."""

from __future__ import annotations

from types import SimpleNamespace

from test_runtime_repair import _claim_world, ready, run  # noqa: F401  (the module fixture)


async def _try(ready, ctx, store, account, *, keep: bool):
    """Claim the one row and give it back. Returns the status, the count and the wait."""
    await ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = null where status = 'pending' "
        f"and tenant_id = '{ctx.tenant_id}'")
    claim = await store.claim_intake_work(ctx, account, ())
    assert claim is not None
    # The store sets the wait by the database's clock, so that clock measures it.
    before = await ready.app.transaction(
        ctx, lambda session: session.fetch_value("select clock_timestamp()"))
    status = await store.release_intake_work(ctx, claim, error="made-up", keep=keep)
    row = await ready.app.transaction(ctx, lambda session: session.fetch_one(
        "select attempts, next_attempt_at from conv_intake_work where interaction_id = %s",
        (claim.interaction_id,)))
    wait = row["next_attempt_at"]
    return (
        status.value, int(row["attempts"]),
        None if wait is None else (wait - before).total_seconds(),
    )


async def _outage(ready: SimpleNamespace) -> None:
    ctx, store, account, _external = await _claim_world(ready, "unread")
    # One ordinary fault first: the outage leaves exactly that count.
    assert (await _try(ready, ctx, store, account, keep=False))[:2] == ("pending", 1)
    waits = []
    for _ in range(20):
        status, attempts, wait = await _try(ready, ctx, store, account, keep=True)
        assert (status, attempts) == ("pending", 1)
        waits.append(wait)
    # The wait still grows, up to its limit.
    assert waits[0] <= 6 and waits[5] >= 30 and 3590 <= waits[-1] <= 3610, waits
    for attempts in range(2, 8):
        assert (await _try(ready, ctx, store, account, keep=False))[:2] == ("pending", attempts)
    # Seven ordinary faults in all: the item is still there for an eighth try.
    await ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = null "
        f"where tenant_id = '{ctx.tenant_id}'")
    claim = await store.claim_intake_work(ctx, account, ())
    assert claim is not None and claim.attempts == 7


def test_twenty_tries_that_could_not_tell_cost_no_attempt(ready: SimpleNamespace) -> None:
    run(_outage(ready))
