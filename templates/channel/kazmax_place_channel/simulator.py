"""An in-memory staff channel. No interactions, no socket, no real people."""

from __future__ import annotations


class PlaceChannelSimulator:
    """Approval cards and a one-time link code. A code works once."""

    def __init__(self) -> None:
        self.cards: list[str] = []
        self._codes: dict[str, str] = {}

    def send_card(self, text: str) -> None:
        """Record one approval card. Nothing is sent to a chat app."""
        self.cards.append(text)

    def issue_code(self, member: str) -> str:
        """A one-time code for one member."""
        code = "one-time"
        self._codes[code] = member
        return code

    def redeem(self, code: str) -> str:
        """The member, once. A second redeem of the same code fails."""
        member = self._codes.pop(code, "")
        if not member:
            raise ValueError("unknown code")
        return member


def demo_simulator() -> None:
    """A card stays here. A link code is spent on the first redeem."""
    sim = PlaceChannelSimulator()
    sim.send_card("approve")
    assert sim.cards == ["approve"]
    assert sim.issue_code("member-1") == "one-time"
    assert sim.redeem("one-time") == "member-1"
    try:
        sim.redeem("one-time")
    except ValueError as exc:
        assert str(exc) == "unknown code"
    else:
        raise AssertionError("a one-time code was redeemed twice")


if __name__ == "guide_example":
    demo_simulator()
