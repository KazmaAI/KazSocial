"""An in-memory Meta for Messenger: it signs made-up webhooks and answers. No socket."""

from __future__ import annotations

import hashlib
import hmac
import json
from urllib.parse import urlsplit

from kazsocial.modules.security.ports import OutboundResponse

PAGE = "100000000000001"
PERSON = "200000000000002"


def message(text: str, at_ms: int, number: int = 1) -> dict:
    return {"sender": {"id": PERSON}, "recipient": {"id": PAGE}, "timestamp": at_ms,
            "message": {"mid": f"made-up-mid-{number}", "text": text}}


class MessengerSimulator:
    """Stands in for HttpClientPort and for the platform that calls the webhook."""

    def __init__(self, secret: str = "made-up-app-secret") -> None:
        self.secret = secret
        self.requests: list[object] = []
        self.status = 200
        self.error: dict = {}
        self.pages = 1

    def sign(self, body: bytes) -> dict[str, str]:
        digest = hmac.new(self.secret.encode(), body, hashlib.sha256).hexdigest()
        return {"x-hub-signature-256": f"sha256={digest}"}

    def webhook(self, *items: dict) -> tuple[dict[str, str], bytes]:
        body = json.dumps(
            {"object": "page", "entry": [{"id": PAGE, "messaging": list(items)}]}).encode("utf-8")
        return self.sign(body), body

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        del ctx
        self.requests.append(request)
        if self.status != 200:
            return _answer(self.status, {"error": self.error})
        path = urlsplit(request.url).path  # type: ignore[attr-defined]
        if path.endswith("/oauth/access_token"):
            return _answer(200, {"access_token": "made-up-user-token"})
        if path.endswith("/me/accounts"):
            return _answer(200, {"data": [
                {"id": PAGE, "name": "Made-up Page", "access_token": "made-up-page-token"},
            ] * self.pages})
        if path.endswith("/messages") and request.method == "POST":  # type: ignore[attr-defined]
            return _answer(200, {"recipient_id": PERSON, "message_id": "made-up-sent-1"})
        if path.endswith("/conversations"):
            return _answer(200, {"data": []})
        return _answer(200, {"success": True})


def _answer(status: int, body: dict) -> OutboundResponse:
    return OutboundResponse(status=status, headers={}, body=json.dumps(body).encode())


def check_doubles() -> dict[str, object]:
    """What ``for_check`` adds to the check's stand-ins: the platform."""
    return {"http": MessengerSimulator()}
