"""An in-memory Discord staff channel. No socket, no real people.

The simulator stands in for Discord: it records the cards an adapter sends,
the requests it made, and the decisions staff clicked. Its content is made up.
"""

from __future__ import annotations

import json

from kazsocial_discord_channel.checks import parse_custom_id
from kazsocial_discord_channel.links import LinkCodes

#: The loopback endpoint a simulated deployment posts to.
DEFAULT_ENDPOINT = "https://127.0.0.1/discord/webhooks/made-up/made-up"


class DiscordChannelSimulator:
    """Approval cards, one-time link codes and component decisions."""

    def __init__(self) -> None:
        self.cards: list[dict[str, object]] = []
        self.decisions: list[dict[str, object]] = []
        self.requests: list[dict[str, object]] = []
        self._links = LinkCodes()
        self._messages = 0

    def send_card(
        self,
        text: str,
        draft_id: str,
        version: str,
        buttons: tuple[str, ...] = (),
        custom_ids: tuple[str, ...] = (),
    ) -> None:
        """Record one approval card bound to the draft version it shows.

        A card has buttons. The labels are the developer's. This records them.
        Every button must name the same draft and version as the card.
        """
        if not str(draft_id).strip() or not str(version).strip():
            raise ValueError("unbound card")
        if not buttons:
            raise ValueError("card has no buttons")
        if custom_ids and len(custom_ids) != len(buttons):
            raise ValueError("one custom id per button")
        if not custom_ids:
            custom_ids = tuple(f"{draft_id}:{version}:{label}" for label in buttons)
        for custom_id in custom_ids:
            parsed = parse_custom_id(custom_id)
            if parsed is None or parsed[0] != draft_id or parsed[1] != version:
                raise ValueError("unbound card")
        self.cards.append({
            "text": text,
            "draft_id": draft_id,
            "version": version,
            "buttons": tuple(buttons),
            "custom_ids": tuple(custom_ids),
        })

    def click(self, card_index: int, label: str, user_id: str) -> dict[str, object]:
        """Record the decision one staff member made on one card.

        The decision is read from the button's custom id, so it names the same
        draft version the card showed. The adapter does not tally it.
        """
        card = self.cards[card_index]
        labels = card["buttons"]
        try:
            index = labels.index(label)  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            raise ValueError("unknown button") from None
        parsed = parse_custom_id(card["custom_ids"][index])  # type: ignore[index]
        if parsed is None or parsed[0] != card["draft_id"] or parsed[1] != card["version"]:
            raise ValueError("card and button disagree")
        decision = {
            "draft_id": parsed[0],
            "version": parsed[1],
            "decision": parsed[2] or "unknown",
            "user_id": user_id,
        }
        self.decisions.append(decision)
        return decision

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
        if isinstance(payload, dict) and payload.get("type") == 1:
            return OutboundResponse(status=200, headers={}, body=b'{"type": 1}')
        self._messages += 1
        answer = {
            "id": f"made-up-message-{self._messages}",
            "channel_id": "made-up-chat",
        }
        return OutboundResponse(
            status=200, headers={}, body=json.dumps(answer).encode("utf-8"),
        )
