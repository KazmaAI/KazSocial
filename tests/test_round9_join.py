"""Round 9, where the repairs meet: a delivery during which something was switched off."""

from __future__ import annotations

import pytest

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
