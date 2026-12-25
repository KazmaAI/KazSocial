"""Round 9, where the repairs meet: a delivery during which something was switched off."""

from __future__ import annotations

from pathlib import Path

import pytest

import test_round8_inlet as polling
from kazsocial.modules.runtime.services import webhooks
from test_round7_inlet import _said, _texts
from test_round9_inlet import _Named, _address_of, _disconnect
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


@pytest.mark.parametrize("what", ["suspended", "disconnected"])
def test_a_message_not_stored_because_of_a_change_is_asked_for_again(
    ready, monkeypatch, what,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", adapter=_Named)
        (name,) = at.names
        verify = webhooks._verify

        async def changed_meanwhile(*args):
            found = await verify(*args)
            if what == "suspended":
                await ready.migrator.execute(
                    "update tenants set status = 'suspended' "
                    f"where id = '{at.world.ctx.tenant_id}'")
            else:
                await _disconnect(at.world.store, at.world.ctx, at.world.accounts[name].id)
            return found

        monkeypatch.setattr(webhooks, "_verify", changed_meanwhile)
        assert (await at.post(_said(name, "m1"))).status == 503
        assert await _texts(ready, at.world) == ""
        # The next delivery finds the state it is in, and is not asked for for ever.
        monkeypatch.setattr(webhooks, "_verify", verify)
        reply = await at.post(_said(name, "m1"))
        assert reply.status == (401 if what == "suspended" else 200)

    run(body())


def test_a_change_undone_before_the_answer_is_asked_for_again_too(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        at = await _address_of(ready, "a", adapter=_Named)
        (name,) = at.names
        take = at.world.host._take

        async def suspended_only_then(*args, **kwargs):
            where = f"where id = '{at.world.ctx.tenant_id}'"
            await ready.migrator.execute(f"update tenants set status = 'suspended' {where}")
            try:
                return await take(*args, **kwargs)
            finally:
                await ready.migrator.execute(f"update tenants set status = 'active' {where}")

        monkeypatch.setattr(at.world.host, "_take", suspended_only_then)
        assert (await at.post(_said(name, "m1"))).status == 503
        assert await _texts(ready, at.world) == ""
        monkeypatch.setattr(at.world.host, "_take", take)
        assert (await at.post(_said(name, "m1"))).status == 200
        assert await _texts(ready, at.world) == "m1=my words"

    run(body())


def test_a_withdrawal_beside_a_message_never_says_the_message_was_taken(ready) -> None:  # noqa: F811
    async def body() -> None:
        at = await _address_of(ready, "a", adapter=_Named)
        (name,) = at.names
        assert (await at.post(_said(name, "m1"))).taken == 1
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{at.world.ctx.tenant_id}'")
        reply = await at.post(_said(name, "m1", kind="made.unsend", text=""), _said(name, "m2"))
        assert reply.status == 401
        # The deletion is honoured all the same, and the other message is not stored.
        assert await _texts(ready, at.world) == "m1="

    run(body())


#: Beside every message, one that another service handles.
_SEEN_TOO = polling._PAGE + '''        if cursor is None:
            return page((), str(len(queue)))
        from dataclasses import replace
        found = page(queue[after:], str(len(queue)))
        return replace(found, interactions=found.interactions + tuple(
            replace(item, external_id=item.external_id + "-seen", text="stop",
                    withdrawals_only=True)
            for item in found.interactions))
'''


def test_the_check_takes_a_polled_report_of_a_withdrawal_alone(tmp_path: Path) -> None:
    assert polling._polls(tmp_path, "kx_r9_seen", _SEEN_TOO) == []
