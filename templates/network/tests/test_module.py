"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.errors import NotWired
from kazmax_place_network.adapters.network import PlaceNetwork
from kazmax_place_network.checks import empty_secret_refused
from kazmax_place_network.simulator import PlaceSimulator


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = PlaceNetwork()
    refused = asyncio.run(adapter.verify_webhook({"x-place-secret": "  "}, b""))
    assert refused is False
    assert asyncio.run(adapter.verify_webhook({}, b"")) is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = PlaceNetwork()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.fetch_new(None, None, None))
    assert caught.value.option_id == "place.network"


def test_floors_check_and_capabilities_answer() -> None:
    from kazmax.modules.conversations.ports import (
        FloorVerdict, NetworkCapabilities, NetworkFloor, ProposedAction,
    )

    adapter = PlaceNetwork()
    floors = asyncio.run(adapter.floors(None))
    assert isinstance(floors[0], NetworkFloor)
    assert floors[0].id == "place.floor.one_rule"
    missing = asyncio.run(adapter.check(None, None))
    assert isinstance(missing[0], FloorVerdict)
    assert missing[0].allowed is False
    seen = asyncio.run(adapter.check(None, ProposedAction("place.publish", "account")))
    assert seen[0].allowed is False
    caps = asyncio.run(adapter.capabilities(None, None))
    assert isinstance(caps, NetworkCapabilities)
    assert caps.reply_window is False
    assert caps.extras["intake"] == "polling"


def test_publish_refuses_a_permit_that_does_not_cover_the_call() -> None:
    class Fake:
        def __init__(self) -> None:
            self.calls: list[object] = []

        async def request(self, ctx: object, request: object) -> object:
            del ctx
            self.calls.append(request)
            return request

    class Content:
        text = "hello"

    fake = Fake()
    adapter = PlaceNetwork({"http": fake})
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(object(), object(), object(), Content()))
    assert fake.calls == []


def test_the_simulator_keeps_text_inside_the_process() -> None:
    sim = PlaceSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.publish("a reply") == "made-up-1"


def demo_add_module() -> None:
    """Add one module to an organisation that already has a profile."""
    import json

    from kazmax.kernel.loader import find_modules
    from kazmax.kernel.registry import registries_at_start
    from kazmax.modules.profiles.services.profiles import add_module, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []

    def query(sql: str) -> str:
        """The organisation's settings and choices, as the database returns them."""
        if "kazmax_tenant_option_choices_json" in sql:
            return "[]"
        return json.dumps([
            {"key": key, "value": value}
            for key, value in profiles["profiles.company"].settings
        ])

    resolved = add_module(
        "i18n", profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append, query=query,
    )
    assert resolved.id
    assert "kazmax_add_module" in written[0]
    assert "governor.public_approval" not in written[0]


if __name__ == "guide_example":
    demo_add_module()


def test_the_add_module_example_runs() -> None:
    demo_add_module()


def demo_apply_profile() -> None:
    """Apply one profile to an organisation. The input it declares is supplied."""
    from kazmax.kernel.loader import find_modules
    from kazmax.kernel.registry import registries_at_start
    from kazmax.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.government"], profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append,
        supplied={"privacy.residency.region": "sa"},
    )
    assert "kazmax_apply_profile" in written[0]


if __name__ == "guide_example":
    demo_apply_profile()


def test_the_apply_profile_example_runs() -> None:
    demo_apply_profile()


def demo_walkthrough() -> None:
    """Wire one capability, build the registry, and fetch through it."""
    import asyncio
    from datetime import datetime, timezone

    from kazmax.modules.conversations.ports import (
        FetchResult, NetworkId, ReceivedInteraction, Visibility,
    )
    from kazmax.modules.runtime.services.registry import AdapterRegistry
    from kazmax_place_network.adapters.network import PlaceNetwork
    from kazmax_place_network.simulator import PlaceSimulator

    class SimulatedPlaceNetwork(PlaceNetwork):
        """The starter with one capability wired: fetching new interactions."""

        async def fetch_new(self, ctx, account_id, cursor):
            del ctx, cursor
            return FetchResult(interactions=tuple(
                ReceivedInteraction(
                    network=NetworkId("place.network"), external_account_id=str(account_id),
                    kind="conversations.mention", external_id=f"made-up-{index}",
                    external_user_id="made-up-user", occurred_at=datetime.now(timezone.utc),
                    visibility=Visibility.PUBLIC, text=text,
                )
                for index, text in enumerate(self.config["simulator"].fetch())
            ))

    sim = PlaceSimulator()
    sim.inject("hello")
    adapter = SimulatedPlaceNetwork({"simulator": sim})
    registry = AdapterRegistry(
        {"place.network": adapter}, {},
        {"place.network": (("conversations.reply", "reply", "in_reply_to"),)},
        {"place.network": "polling"},
    )
    assert registry.binding("place.network", "conversations.reply") == ("reply", "in_reply_to")
    assert registry.intake("place.network") == "polling"
    fetched = asyncio.run(
        registry.network("place.network").fetch_new(None, "made-up-account", None)
    )
    assert [item.text for item in fetched.interactions] == ["hello"]
    assert sim.fetch() == ()


def test_the_walkthrough_runs() -> None:
    demo_walkthrough()
