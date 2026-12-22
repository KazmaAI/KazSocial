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
    """Wire fetch_new, poll through Host, and keep each event's id stable."""
    import asyncio
    from datetime import datetime, timezone
    from uuid import uuid4

    from kazmax.kernel.context import Actor, ActorKind, Context
    from kazmax.kernel.ids import TenantId, WorkspaceId
    from kazmax.kernel.registry import Registries, Registered, RegistryKind, registries_at_start
    from kazmax.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, FetchResult, IntakeBatch,
        NetworkId, ReceivedInteraction, Visibility,
    )
    from kazmax.modules.runtime.services.host import Host
    from kazmax.modules.runtime.services.registry import AdapterRegistry
    from kazmax_place_network.adapters.network import PlaceNetwork
    from kazmax_place_network.simulator import PlaceSimulator

    class AlwaysOpen:
        """The organisation has the module and its network option on."""

        async def transaction(self, ctx, work):
            del ctx

            class Session:
                async def fetch_value(self, sql, args=()):
                    del sql, args
                    return True

            return await work(Session())

    class StoredConversations:
        """The few store answers one poll needs, and the batch it stored."""

        config = {"database": AlwaysOpen()}

        def __init__(self, account, registries) -> None:
            self.account = account
            self.registries = registries
            self.saved = None
            self.kept = ()

        async def get_account(self, ctx, account_id):
            del ctx
            assert account_id == self.account.id
            return self.account

        async def intake_cursor(self, ctx, account_id, stream):
            del ctx, account_id, stream
            return self.saved

        async def advance_intake(self, ctx, cursor, interactions, *, people=(), conversations=()):
            del ctx, people, conversations
            self.saved = cursor
            self.kept = interactions
            return IntakeBatch(
                cursor=cursor, interaction_ids=tuple(item.id for item in interactions),
            )

    class SimulatedPlaceNetwork(PlaceNetwork):
        """The starter with one capability wired: fetching new interactions."""

        async def fetch_new(self, ctx, account_id, cursor):
            # account_id is KazmaX's internal id. The platform wants its own.
            account = await self.config["accounts"].get_account(ctx, account_id)
            start = 0 if cursor is None else int(cursor)
            events = self.config["simulator"].fetch()
            return FetchResult(
                interactions=tuple(
                    ReceivedInteraction(
                        network=NetworkId("place.network"),
                        external_account_id=account.external_id,
                        kind="conversations.mention",
                        external_id=f"made-up-{start + index}",
                        external_user_id="made-up-user",
                        occurred_at=datetime.now(timezone.utc),
                        visibility=Visibility.PUBLIC,
                        text=text,
                    )
                    for index, text in enumerate(events)
                ),
                cursor=str(start + len(events)),
            )

    base = registries_at_start()
    extra = () if "place.network" in base.ids(RegistryKind.OPTIONS) else (
        Registered(RegistryKind.OPTIONS, "place.network", "kazmax_place_network", None),
    )
    registries = Registries(base.entries + extra)
    account = ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=WorkspaceId(uuid4()),
        network=NetworkId("place.network"), external_id="12345", handle="made-up",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
    )
    assert str(account.id) != account.external_id  # the internal id is not the platform's
    store = StoredConversations(account, registries)
    sim = PlaceSimulator()
    sim.inject("hello")
    adapter = SimulatedPlaceNetwork({"simulator": sim, "accounts": store})
    registry = AdapterRegistry(
        {"place.network": adapter}, {}, {}, {"place.network": "polling"},
    )
    ctx = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="walkthrough",
    )
    host = Host(registry, store, None)
    assert asyncio.run(host.poll(ctx, account.id)) == 0
    assert [item.external_id for item in store.kept] == ["made-up-0"]
    assert store.saved.cursor == "1"
    sim.inject("again")
    assert asyncio.run(host.poll(ctx, account.id)) == 0
    assert [item.external_id for item in store.kept] == ["made-up-1"]
    assert store.saved.cursor == "2"


def test_the_walkthrough_runs() -> None:
    demo_walkthrough()


def test_the_profile_runs_one_reply_route() -> None:
    """One reply route is consistent from declaration to a simulated delivery.

    The flow names ``place.reply``: it is a registered flow action and action
    kind, the unmodified profile turns its option on, the adapter binds it,
    and the simulated reply answers.
    """
    import asyncio
    from uuid import uuid4

    from kazmax.kernel.effects import EffectResult, Outcome
    from kazmax.kernel.loader import find_modules
    from kazmax.kernel.registry import RegistryKind, registries_at_start
    from kazmax.modules.profiles.services.profiles import examine, load_registered
    from kazmax.modules.runtime.services.registry import AdapterRegistry
    from kazmax_place_network.adapters.network import PlaceNetwork
    from kazmax_place_network.kinds import ACTION_METHODS
    from kazmax_place_network.simulator import PlaceSimulator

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
            text = getattr(content, "text", "")
            return EffectResult(
                outcome=Outcome.DONE, effect_id=uuid4(),
                external_id=self.config["simulator"].publish(f"{in_reply_to_external_id}: {text}"),
            )

    sim = PlaceSimulator()
    registry = AdapterRegistry(
        {"place.network": SimulatedPlaceNetwork({"simulator": sim})}, {},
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
    assert sim.posts == ["made-up-post: hello"]


def test_the_starter_enforces_the_organisations_reply_limit() -> None:
    """One organisation stored 20. Its longer reply is refused before the send."""
    import asyncio
    from types import SimpleNamespace
    from uuid import uuid4

    from kazmax.kernel.errors import RefusedBeforeEffect
    from kazmax.kernel.registry import Registered, Registries, RegistryKind
    from kazmax.modules.profiles.adapters.settings import OrganisationSettings
    from kazmax_place_network.settings import SETTINGS

    stricter, other = SimpleNamespace(tenant_id=uuid4()), SimpleNamespace(tenant_id=uuid4())

    class Stored:
        async def transaction(self, ctx, work):
            class Session:
                async def fetch_value(self, sql, args):
                    del sql
                    return "20" if args[0] == stricter.tenant_id else None

            return await work(Session())

    registries = Registries(tuple(
        Registered(RegistryKind.SETTINGS, item.id, "place.network", item) for item in SETTINGS
    ))
    settings = OrganisationSettings(
        {"database": Stored(), "module_id": "place.network"}, registries=registries,
    )
    content = SimpleNamespace(text="x" * 21)
    adapter = PlaceNetwork({"settings": settings})
    with pytest.raises(RefusedBeforeEffect) as caught:
        asyncio.run(adapter.reply(stricter, None, "account", "post", content))
    assert caught.value.reason == "reply_too_long"
    with pytest.raises(NotWired):  # within 500: it reaches the stub
        asyncio.run(adapter.reply(other, None, "account", "post", content))
    with pytest.raises(NotWired):  # no reader: nothing is sent
        asyncio.run(PlaceNetwork().reply(other, None, "account", "post", content))
