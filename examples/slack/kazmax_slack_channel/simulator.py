"""An in-memory staff channel. No interactions, no socket, no real people.

This is not ``ChannelLinkStore``. A code seen twice links nobody. A card
records the draft version it showed. It does not tally the decision.
"""

from __future__ import annotations

from kazmax_slack_channel.checks import version_shown


class SlackChannelSimulator:
    """Approval cards and a one-time link code. A code works once."""

    def __init__(self) -> None:
        self.cards: list[dict[str, str]] = []
        self._codes: dict[str, str] = {}

    def send_card(self, text: str, draft_id: str, version: str) -> None:
        """Record one approval card bound to the draft version shown.

        Nothing is sent to a chat app. A missing draft or version is refused.
        """
        if not isinstance(text, str) or not isinstance(draft_id, str):
            raise ValueError("unbound card")
        if not draft_id.strip() or not version_shown(version, version):
            raise ValueError("unbound card")
        self.cards.append({"text": text, "draft_id": draft_id, "version": version})

    def shown(self, draft_id: str, version: str) -> str:
        """``shown`` when a card carries this draft version. No row is written."""
        for card in self.cards:
            if card["draft_id"] == draft_id and version_shown(card["version"], version):
                return "shown"
        raise ValueError("version was not shown")

    def issue_code(self, member: str) -> str:
        """A one-time code for one member. An outstanding code is not replaced."""
        code = "one-time"
        if code in self._codes:
            raise ValueError("code already outstanding")
        if not isinstance(member, str) or not member.strip():
            raise ValueError("unknown member")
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
    sim = SlackChannelSimulator()
    sim.send_card("approve", "draft-1", "v1")
    assert sim.cards == [{"text": "approve", "draft_id": "draft-1", "version": "v1"}]
    assert sim.shown("draft-1", "v1") == "shown"
    try:
        sim.shown("draft-1", "v2")
    except ValueError as exc:
        assert str(exc) == "version was not shown"
    else:
        raise AssertionError("a card approved a version it did not show")
    assert sim.issue_code("member-1") == "one-time"
    try:
        sim.issue_code("member-2")
    except ValueError as exc:
        assert str(exc) == "code already outstanding"
    else:
        raise AssertionError("one code was issued twice")
    assert sim.redeem("one-time") == "member-1"
    try:
        sim.redeem("one-time")
    except ValueError as exc:
        assert str(exc) == "unknown code"
    else:
        raise AssertionError("a one-time code was redeemed twice")


if __name__ == "__main__":
    demo_simulator()
