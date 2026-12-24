"""A made-up Instagram: signed deliveries and an HTTP client that records sends.

It opens no socket. Every word in it is made up.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.security.ports import OutboundResponse, sign_request_headers
from kazsocial_instagram_network.adapters.network import SCHEME


def message(sender: str, mid: str, text: str, *, at: float | None = None, **extra) -> dict:
    """One entry[].messaging[] item."""
    ms = int((time.time() if at is None else at) * 1000)
    return {"sender": {"id": sender}, "timestamp": ms, "message": {"mid": mid, "text": text, **extra}}


def edit(sender: str, mid: str, text: str, number: int = 1) -> dict:
    return {"sender": {"id": sender}, "timestamp": int(time.time() * 1000),
            "message_edit": {"mid": mid, "text": text, "num_edit": number}}


def comment(sender: str, comment_id: str, text: str) -> dict:
    return {"field": "comments", "value": {
        "id": comment_id, "from": {"id": sender, "username": f"user_{sender}"}, "text": text,
        "media": {"id": "made-up-media"}}}


def delivery(secret: str, *accounts: tuple[str, list[dict]]) -> tuple[dict[str, str], bytes]:
    """One signed delivery with one entry for each (account id, items)."""
    entries = []
    for account, items in accounts:
        entry: dict = {"id": account, "time": int(time.time())}
        entry["messaging"] = [
            {**item, "recipient": {"id": account}} for item in items if "sender" in item]
        entry["changes"] = [item for item in items if "field" in item]
        entries.append(entry)
    body = json.dumps({"object": "instagram", "entry": entries}).encode("utf-8")
    headers = sign_request_headers(
        SCHEME, secret, body, message_id="made-up", timestamp=datetime.now(timezone.utc))
    return headers, body


class InstagramSimulator:
    """An HttpClientPort. ``mode`` is what the next sends meet."""

    def __init__(self) -> None:
        self.sent: list[object] = []
        self.mode = "ok"

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        del ctx
        self.sent.append(request)
        if self.mode == "silence":
            raise ConfigError("made-up timeout مهلة وهمية")
        errors = {"expired": (401, 190), "rate": (400, 4), "gone": (400, 100)}
        if self.mode in errors:
            status, code = errors[self.mode]
            return _answer(status, {"error": {"type": "OAuthException", "code": code}})
        number = f"made-up-sent-{len(self.sent)}"
        return _answer(200, {"id": number, "message_id": number})


def _answer(status: int, body: dict) -> OutboundResponse:
    return OutboundResponse(status=status, headers={}, body=json.dumps(body).encode("utf-8"))
