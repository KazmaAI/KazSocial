"""The tests of ``simulator.py``. Delete this file together with it."""

from __future__ import annotations

import asyncio

from kazsocial_place_network.simulator import PlaceSimulator, demo_answers_by_request


def test_the_simulator_keeps_text_inside_the_process() -> None:
    sim = PlaceSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.publish("a reply") == "made-up-1"


def test_one_answer_per_request_runs() -> None:
    demo_answers_by_request()


def demo_walkthrough() -> None:
    """Wire fetch_new, poll through Host, and keep each event's id stable."""
    import asyncio
    from datetime import datetime, timezone
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId
    from kazsocial.kernel.registry import Registries, Registered, RegistryKind, registries_at_start
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, FetchResult, IntakeBatch,
        NetworkId, ReceivedInteraction, Visibility,
    )
    from kazsocial.modules.runtime.services.host import Host
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_place_network.adapters.network import PlaceNetwork
    from kazsocial_place_network.simulator import PlaceSimulator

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
            # account_id is KazSocial's internal id. The platform wants its own.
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
        Registered(RegistryKind.OPTIONS, "place.network", "kazsocial_place_network", None),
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
