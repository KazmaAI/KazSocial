"""An in-memory Discord staff channel. No socket, no real people.

The simulator stands in for Discord: it records the cards an adapter sends,
the requests it made, and the decisions staff clicked. Its content is made up.
"""

from __future__ import annotations

import json

from kazsocial_discord_channel.links import LinkCodes

class DiscordChannelSimulator:
    """Approval cards, one-time link codes and component decisions."""

    def __init__(self) -> None:
        self.cards: list[dict[str, object]] = []
        self.decisions: list[dict[str, object]] = []
        self.requests: list[dict[str, object]] = []
        self._links = LinkCodes()
        self._messages = 0
        self._presses = 0

    def click(self, card_index: int, label: str, user_id: str) -> dict[str, object]:
        """The interaction Discord sends when one person presses one button."""
        row = self.cards[card_index]["components"][0]["components"]  # type: ignore[index]
        custom_id = next((b["custom_id"] for b in row if b["label"] == label), None)
        if custom_id is None:
            raise ValueError("unknown button")
        self._presses += 1
        press = {
            "id": f"made-up-interaction-{self._presses}",
            "token": "made-up-interaction-token",
            "type": 3,
            "channel_id": self.cards[card_index]["channel_id"],
            "channel": {"id": self.cards[card_index]["channel_id"], "type": 1},
            "user": {"id": user_id},
            "data": {"component_type": 2, "custom_id": custom_id},
        }
        self.decisions.append(press)
        return press

    def issue_code(self, member: str) -> str:
        """A fresh code for one member. Another member gets another code."""
        return self._links.issue(member)

    def redeem(self, code: str) -> str:
        """The member, once. A second redeem of the same code fails."""
        return self._links.redeem(code)

    def receive(self, request: object) -> object:
        """Answer one OutboundRequest as Discord would. No socket is opened."""
        from kazsocial.modules.security.ports import OutboundResponse

        url = str(getattr(request, "url", ""))
        body = getattr(request, "body", b"") or b""
        try:
            payload = json.loads(body.decode("utf-8"))
        except (AttributeError, UnicodeDecodeError, ValueError):
            return OutboundResponse(status=400, headers={}, body=b"{}")
        self.requests.append({"url": url, "payload": payload})
        if not url.startswith("https://127.0.0.1/"):
            return OutboundResponse(status=403, headers={}, body=b"{}")
        if url.endswith("/callback"):
            return OutboundResponse(status=204, headers={}, body=b"")
        if not url.endswith("/messages"):
            return OutboundResponse(status=200, headers={}, body=b"{}")
        self._messages += 1
        channel = url.rsplit("/", 2)[1]
        self.cards.append({"channel_id": channel, **payload})
        answer = {"id": f"made-up-message-{self._messages}", "channel_id": channel}
        return OutboundResponse(
            status=200, headers={}, body=json.dumps(answer).encode("utf-8"),
        )
