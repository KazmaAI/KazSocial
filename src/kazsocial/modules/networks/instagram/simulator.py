"""An in-memory Meta for Instagram: it signs made-up webhooks and answers. No socket."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs, urlsplit

from kazsocial.modules.security.ports import OutboundResponse

ACCOUNT = "300000000000003"
PAGE = "100000000000001"
PERSON = "200000000000002"


def message(text: str, at_ms: int, number: int = 1) -> dict:
    return {"sender": {"id": PERSON}, "recipient": {"id": ACCOUNT}, "timestamp": at_ms,
            "message": {"mid": f"made-up-mid-{number}", "text": text}}


def comment(text: str, number: int = 1) -> dict:
    return {"field": "comments", "value": {
        "comment_id": f"40000{number}", "text": text,
        "from": {"id": PERSON, "username": "made_up_person"}, "media": {"id": "500"}}}


class InstagramSimulator:
    """Stands in for HttpClientPort and for the platform that calls the webhook."""

    def __init__(self, secret: str = "made-up-app-secret") -> None:
        self.secret = secret
        self.requests: list[object] = []
        self.status = 200
        self.error: dict = {}
        self.hidden = False
        self.used = 0

    def sign(self, body: bytes) -> dict[str, str]:
        digest = hmac.new(self.secret.encode(), body, hashlib.sha256).hexdigest()
        return {"x-hub-signature-256": f"sha256={digest}"}

    def webhook(
        self, messaging: tuple = (), changes: tuple = (), at: int | None = None,
    ) -> tuple[dict[str, str], bytes]:
        entry = {"id": ACCOUNT, "time": int(time.time()) if at is None else at,
                 "messaging": list(messaging), "changes": list(changes)}
        body = json.dumps({"object": "instagram", "entry": [entry]}).encode("utf-8")
        return self.sign(body), body

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        del ctx
        self.requests.append(request)
        if self.status != 200:
            return _answer(self.status, {"error": self.error})
        url = urlsplit(request.url)  # type: ignore[attr-defined]
        path, method = url.path, request.method  # type: ignore[attr-defined]
        fields = parse_qs(url.query).get("fields", [""])[0]
        if path.endswith("/oauth/access_token"):
            return _answer(200, {"access_token": "made-up-user-token"})
        if path.endswith("/me/accounts"):
            return _answer(200, {"data": [
                {"id": PAGE, "name": "Made-up Page", "access_token": "made-up-page-token"}]})
        if fields == "instagram_business_account":
            return _answer(200, {"instagram_business_account": {"id": ACCOUNT}})
        if fields == "username":
            return _answer(200, {"username": "made_up"})
        if fields == "hidden":
            return _answer(200, {"hidden": self.hidden})
        if path.endswith("/content_publishing_limit"):
            return _answer(200, {"data": [
                {"quota_usage": self.used, "config": {"quota_total": 50}}]})
        if method == "POST" and path.endswith("/messages"):
            return _answer(200, {"recipient_id": PERSON, "message_id": "made-up-sent-1"})
        if method == "POST" and path.endswith(("/replies", "/mentions")):
            return _answer(200, {"id": "900"})
        if method == "POST" and path.endswith("/media"):
            return _answer(200, {"id": "600"})
        if method == "POST" and path.endswith("/media_publish"):
            return _answer(200, {"id": "700"})
        if path.endswith("/conversations"):
            return _answer(200, {"data": []})
        return _answer(200, {"success": True})


def _answer(status: int, body: dict) -> OutboundResponse:
    return OutboundResponse(status=status, headers={}, body=json.dumps(body).encode())


def check_doubles() -> dict[str, object]:
    """What ``for_check`` adds to the check's stand-ins: the platform."""
    return {"http": InstagramSimulator()}
