"""An in-memory WhatsApp: it signs made-up webhooks and records what would be sent. No socket."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone

from kazsocial.modules.security.ports import OutboundResponse

PHONE_NUMBER_ID = "100000000000001"
USER = "SA.1000000000000000001"


class WhatsAppSimulator:
    """Stands in for HttpClientPort and for the platform that calls the webhook."""

    def __init__(self, secret: str = "made-up-app-secret") -> None:
        self.secret = secret
        self.requests: list[object] = []
        self.status = 200
        self.error_code: int | None = None
        #: Raised instead of answering, as a timeout is.
        self.fails: Exception | None = None

    def sign(self, body: bytes) -> dict[str, str]:
        """As Meta signs: ``sha256=`` and the hex HMAC of the raw body."""
        digest = hmac.new(self.secret.encode(), body, hashlib.sha256).hexdigest()
        return {"x-hub-signature-256": f"sha256={digest}"}

    def webhook(self, *values: dict, field: str = "messages") -> tuple[dict[str, str], bytes]:
        """Headers and body of one delivery."""
        body = json.dumps({
            "object": "whatsapp_business_account",
            "entry": [{"id": "200000000000002",
                       "changes": [{"field": field, "value": value} for value in values]}],
        }).encode("utf-8")
        return self.sign(body), body

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        del ctx
        self.requests.append(request)
        if self.fails is not None:
            raise self.fails
        if self.status == 200:
            answer: dict = {"messaging_product": "whatsapp",
                            "messages": [{"id": f"wamid.sent-{len(self.requests)}"}]}
        else:
            answer = {"error": {"code": self.error_code}}
        return OutboundResponse(status=self.status, headers={}, body=json.dumps(answer).encode())


def _value(**more: object) -> dict:
    return {"messaging_product": "whatsapp",
            "metadata": {"phone_number_id": PHONE_NUMBER_ID}, **more}


def message(text: str, number: int = 1, at: datetime | None = None, user: str = USER) -> dict:
    """The ``value`` of one incoming text message."""
    stamp = str(int((at or datetime.now(timezone.utc)).timestamp()))
    return _value(
        contacts=[{"profile": {"name": "Made Up"}, "user_id": user}],
        messages=[{"from_user_id": user, "id": f"wamid.made-up-{number}", "timestamp": stamp,
                   "type": "text", "text": {"body": text}}],
    )


def status(sent_id: str, state: str, *, code: int | None = None, title: str = "") -> dict:
    """The ``value`` of one delivery status."""
    item: dict = {"id": sent_id, "status": state, "recipient_user_id": USER,
                  "timestamp": str(int(datetime.now(timezone.utc).timestamp()))}
    if code is not None:
        item["errors"] = [{"code": code, "title": title}]
    return _value(statuses=[item])
