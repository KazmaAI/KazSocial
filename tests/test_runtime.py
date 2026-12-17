"""The runtime builds adapters from installed modules and does not name a platform."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import NotWired
from kazmax.kernel.ids import new_id
from kazmax.kernel.loader import find_modules
from kazmax.kernel.registry import registries_at_start
from kazmax.modules.effects.ports import journal_reconciliation
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.runtime.services.registry import build_registry


def test_the_registry_binds_a_network_and_a_channel() -> None:
    """Installed modules become adapters. The reply action names a port method."""
    modules = find_modules()
    registries = registries_at_start(modules)
    registry = build_registry(modules, registries, {})
    network = registry.network("x.network")
    channel = registry.channel("channel.telegram")
    assert network.option_id == "x.network"
    assert channel.option_id == "channel.telegram"
    assert registry.binding("x.network", "conversations.reply") == ("reply", "in_reply_to")
    assert registry.binding("x.network", "conversations.send_private") == ("send_private", "person")
    assert registry.intake("x.network") == "polling"


def test_reconciliation_maps_done_refused_and_unknown() -> None:
    """One map: done happened, refused did not, unknown still cannot tell."""
    effect_id = new_id()
    done = journal_reconciliation(
        EffectResult(Outcome.DONE, effect_id, external_id="post-1"), checked_by="unit",
    )
    refused = journal_reconciliation(EffectResult(Outcome.REFUSED, effect_id), checked_by="unit")
    unknown = journal_reconciliation(EffectResult(Outcome.UNKNOWN, effect_id), checked_by="unit")
    assert done.happened is True and done.external_id == "post-1"
    assert refused.happened is False
    assert unknown.happened is None


def test_stream_intake_is_unwired() -> None:
    """Stream is declared and raises NotWired. It does not open a connection."""

    class Accounts:
        async def get_account(self, ctx, account_id):
            del ctx, account_id

            class Account:
                network = "sample.network"
                id = "account"

            return Account()

    class Streams:
        def intake(self, network_id):
            del network_id
            return "stream"

        def network(self, network_id):
            del network_id
            raise AssertionError("stream intake must not ask for an adapter")

    host = Host(Streams(), Accounts(), None)
    with pytest.raises(NotWired) as caught:
        asyncio.run(host.poll(None, "account"))
    assert caught.value.option_id == "runtime.intake.stream"
