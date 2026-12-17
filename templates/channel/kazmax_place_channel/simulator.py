"""An in-memory staff channel. No interactions, no socket, no real people."""

from __future__ import annotations


class PlaceChannelSimulator:
    """Approval cards and a one-time link code. A code works once."""

    def __init__(self) -> None:
        self.cards: list[dict[str, str]] = []
        self._codes: dict[str, str] = {}

    def send_card(self, text: str, draft_id: str, version: str) -> None:
        """Record one approval card bound to the draft version it shows."""
        if not str(draft_id).strip() or not str(version).strip():
            raise ValueError("unbound card")
        self.cards.append({"text": text, "draft_id": draft_id, "version": version})

    def issue_code(self, member: str) -> str:
        """A fresh code for one member. Another member gets another code."""
        import uuid

        if not isinstance(member, str) or not member.strip():
            raise ValueError("unknown member")
        if member in self._codes.values():
            raise ValueError("code already outstanding")
        code = uuid.uuid4().hex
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
    sim.send_card("approve", "draft-1", "1")
    assert sim.cards == [{"text": "approve", "draft_id": "draft-1", "version": "1"}]
    try:
        sim.send_card("approve", "", "")
    except ValueError as exc:
        assert str(exc) == "unbound card"
    else:
        raise AssertionError("a card accepted a blank version")
    first = sim.issue_code("member-1")
    second = sim.issue_code("member-2")
    assert first != second
    assert len(first) == 32
    assert sim.redeem(first) == "member-1"
    assert sim.redeem(second) == "member-2"
    try:
        sim.redeem(first)
    except ValueError as exc:
        assert str(exc) == "unknown code"
    else:
        raise AssertionError("a one-time code was redeemed twice")


if __name__ == "guide_example":
    demo_simulator()
