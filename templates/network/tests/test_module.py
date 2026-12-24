"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial_place_network.adapters.network import PlaceNetwork


def test_an_empty_secret_is_refused() -> None:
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
    from kazsocial.modules.conversations.ports import (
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
    assert caps.reply_window is None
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


def demo_add_module() -> None:
    """Add one module to an organisation that already has a profile."""
    import json

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []

    def query(sql: str) -> str:
        """The organisation's settings and choices, as the database returns them."""
        if "kazsocial_tenant_option_choices_json" in sql:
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
    assert "kazsocial_add_module" in written[0]
    assert "governor.public_approval" not in written[0]


if __name__ == "guide_example":
    demo_add_module()


def test_the_add_module_example_runs() -> None:
    demo_add_module()


def demo_apply_profile() -> None:
    """Apply one profile to an organisation. The input it declares is supplied."""
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.government"], profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append,
        supplied={"privacy.residency.region": "sa"},
    )
    assert "kazsocial_apply_profile" in written[0]


if __name__ == "guide_example":
    demo_apply_profile()


def test_the_apply_profile_example_runs() -> None:
    demo_apply_profile()


def test_the_profile_runs_one_reply_route() -> None:
    """One reply route is consistent from declaration to a made-up delivery.

    The flow names ``place.reply``: it is a registered flow action and action
    kind, the unmodified profile turns its option on, the adapter binds it,
    and a made-up delivery answers.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import RegistryKind, registries_at_start
    from kazsocial.modules.profiles.services.profiles import examine, load_registered
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_place_network.adapters.network import PlaceNetwork
    from kazsocial_place_network.kinds import ACTION_METHODS
    
    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    problems, resolved = examine(profiles["place.profile"], profiles, modules, registries)
    assert problems == ()
    assert "place.reply" in resolved.options_on
    assert "place.reply" in registries.ids(RegistryKind.FLOW_ACTIONS)
    assert "place.reply" in registries.ids(RegistryKind.ACTION_KINDS)

    class SimulatedPlaceNetwork(PlaceNetwork):
        """The starter with one capability wired: delivering a reply."""

        async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
            del ctx, permit, account_id
            self.config["sent"].append(f"{in_reply_to_external_id}: {content.text}")
            return EffectResult(outcome=Outcome.DONE, effect_id=uuid4(), external_id="made-up-1")

    sent: list[str] = []
    registry = AdapterRegistry(
        {"place.network": SimulatedPlaceNetwork({"sent": sent})}, {},
        {"place.network": tuple(ACTION_METHODS)}, {},
    )
    method, role = registry.binding("place.network", "place.reply")
    assert (method, role) == ("reply", "in_reply_to")
    assert registry.binding("place.network", "conversations.reply") == ("reply", "in_reply_to")

    class Content:
        text = "hello"

    result = asyncio.run(
        getattr(registry.network("place.network"), method)(
            None, None, "made-up-account", "made-up-post", Content(),
        )
    )
    assert result.outcome is Outcome.DONE
    assert sent == ["made-up-post: hello"]


def test_the_starter_enforces_the_organisations_reply_limit() -> None:
    """One organisation stored 20. Its longer reply is refused before the send."""
    import asyncio
    from types import SimpleNamespace
    from uuid import uuid4

    from kazsocial.kernel.errors import RefusedBeforeEffect

    stricter, other = SimpleNamespace(tenant_id=uuid4()), SimpleNamespace(tenant_id=uuid4())

    class Stored:
        async def value(self, ctx, setting_id):
            assert setting_id == "place.reply.max_chars"
            return 20 if ctx.tenant_id == stricter.tenant_id else 500

    settings = Stored()
    content = SimpleNamespace(text="x" * 21)
    adapter = PlaceNetwork({"settings": settings})
    with pytest.raises(RefusedBeforeEffect) as caught:
        asyncio.run(adapter.reply(stricter, None, "account", "post", content))
    assert caught.value.reason == "reply_too_long"
    with pytest.raises(NotWired):  # within 500: it reaches the stub
        asyncio.run(adapter.reply(other, None, "account", "post", content))
    with pytest.raises(NotWired):  # no reader: nothing is sent
        asyncio.run(PlaceNetwork().reply(other, None, "account", "post", content))
