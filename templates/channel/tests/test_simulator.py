"""The tests of ``simulator.py``. Delete this file together with it."""

from __future__ import annotations

import pytest

from kazsocial_desk_channel.simulator import DeskChannelSimulator


def test_a_link_code_works_once() -> None:
    sim = DeskChannelSimulator()
    sim.send_card("approve", "draft-1", "1", ("approve",))
    assert sim.cards[0]["version"] == "1"
    assert sim.cards[0]["buttons"] == ("approve",)
    with pytest.raises(ValueError, match="card has no buttons"):
        sim.send_card("approve", "draft-1", "1")
    with pytest.raises(ValueError, match="unbound card"):
        sim.send_card("approve", "", "")
    first = sim.issue_code("member-1")
    second = sim.issue_code("member-2")
    assert first != second
    assert first != "one-time"
    assert sim.redeem(first) == "member-1"
    assert sim.redeem(second) == "member-2"
    with pytest.raises(ValueError, match="unknown code"):
        sim.redeem(first)


def demo_walkthrough() -> None:
    """Wire one capability, build the registry, and send a card through it."""
    import asyncio

    from kazsocial.modules.channels.ports import Button, OutgoingCard, SentMessage
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_desk_channel.adapters.channel import DeskChannel
    from kazsocial_desk_channel.simulator import DeskChannelSimulator

    class SimulatedDeskChannel(DeskChannel):
        """The starter with one capability wired: sending a card."""

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection
            sim = self.config["simulator"]
            sim.send_card(card.body, "made-up-draft", "1", tuple(b.label for b in card.buttons))
            return SentMessage(external_id=f"made-up-{len(sim.cards)}", chat_id=chat_id)

    sim = DeskChannelSimulator()
    adapter = SimulatedDeskChannel({"simulator": sim})
    registry = AdapterRegistry({}, {"desk.channel": adapter}, {}, {})
    card = OutgoingCard(
        title="Approve", body="hello", buttons=(Button("Approve", "approve:1"),),
    )
    sent = asyncio.run(
        registry.channel("desk.channel").send_card(None, object(), "chat", card)
    )
    assert sent.chat_id == "chat"
    assert sim.cards[0]["buttons"] == ("Approve",)


def test_the_walkthrough_runs() -> None:
    demo_walkthrough()
