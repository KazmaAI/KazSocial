"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.errors import NotWired
from kazmax_bluesky_network.adapters.network import BlueskyNetwork
from kazmax_bluesky_network.checks import empty_secret_refused
from kazmax_bluesky_network.simulator import BlueskySimulator


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = BlueskyNetwork()
    refused = asyncio.run(adapter.verify_webhook({"x-bluesky-secret": "  "}, b""))
    assert refused is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = BlueskyNetwork()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.floors(None))
    assert caught.value.option_id == "bluesky.network"


def test_publish_calls_the_http_port_and_does_not_finish() -> None:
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
    adapter = BlueskyNetwork({"http": fake})
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(object(), object(), object(), Content()))
    assert fake.calls
    assert getattr(fake.calls[0], "url") == "https://127.0.0.1/bluesky"
    assert "secret://" not in getattr(fake.calls[0], "url")


def test_a_raw_token_is_not_sent() -> None:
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
    adapter = BlueskyNetwork({"http": fake, "secret": "not-a-vault-token"})
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(object(), object(), object(), Content()))
    assert fake.calls == []


def test_the_simulator_keeps_text_inside_the_process() -> None:
    sim = BlueskySimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.actor == "made-up.test"


def test_profile_does_not_turn_on_a_floor_or_a_held_id() -> None:
    import tomllib
    from pathlib import Path

    from kazmax_bluesky_network.kinds import (
        ACTION_KINDS,
        FLOORS,
        HELD,
        INTERACTION_KINDS,
        NETWORKS,
        PUBLIC_ACTIONS,
    )
    from kazmax_bluesky_network.options import OPTIONS
    from kazmax_bluesky_network.settings import SETTINGS

    path = (
        Path(__file__).resolve().parents[1]
        / "kazmax_bluesky_network"
        / "profiles"
        / "bluesky.profile.toml"
    )
    profile = tomllib.loads(path.read_text(encoding="utf-8"))
    turned_on = set(profile["options_on"])
    banned = {item.id for item in FLOORS} | {item.id for item in HELD}
    assert turned_on.isdisjoint(banned)
    assert "bluesky.publish" in turned_on
    actions = {item.id for item in ACTION_KINDS}
    assert {item.id for item in PUBLIC_ACTIONS} <= actions
    assert "bluesky.direct_message.send" not in {item.id for item in PUBLIC_ACTIONS}
    ids = [
        item.id
        for group in (NETWORKS, INTERACTION_KINDS, ACTION_KINDS, PUBLIC_ACTIONS, FLOORS, HELD)
        for item in group
    ]
    ids.extend(item.id for item in OPTIONS)
    ids.extend(item.id for item in SETTINGS)
    assert all(item.startswith("bluesky.") for item in ids)
    for setting in SETTINGS:
        chosen = profile["settings"][setting.id]
        assert setting.minimum <= chosen <= setting.maximum


def test_only_the_direct_message_kind_is_private() -> None:
    from pathlib import Path

    sql = (
        Path(__file__).resolve().parents[1]
        / "kazmax_bluesky_network"
        / "migrations"
        / "0001_notes.sql"
    ).read_text(encoding="utf-8")
    assert "update of kind, lifted_at" in sql
    assert "bluesky.direct_message" in sql
    assert "bluesky.mention" not in sql
    assert "force row level security" in sql
    assert "kazmax.tenant_id" in sql
