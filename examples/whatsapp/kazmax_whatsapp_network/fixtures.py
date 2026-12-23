"""The signed webhook the check uses. Everything here is made up."""

from __future__ import annotations

import hashlib
import hmac
import json

_SECRET = "made-up-app-secret"
_PAGE = (
    "https://developers.facebook.com/documentation/business-messaging/whatsapp/"
    "webhooks/create-webhook-endpoint"
)
_BODY = json.dumps({
    "object": "whatsapp_business_account",
    "entry": [{"id": "100", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": "200"},
        "messages": [{"from": "15550000001", "id": "wamid.made-up-1",
                      "timestamp": "1700000000", "type": "text",
                      "text": {"body": "hello"}}],
    }}]}],
}).encode()


def sign(body: bytes) -> dict[str, str]:
    """The headers Meta would send with *body*."""
    digest = hmac.new(_SECRET.encode(), body, hashlib.sha256)
    return {"X-Hub-Signature-256": "sha256=" + digest.hexdigest()}


SIGNED_WEBHOOK = {
    "secret": _SECRET,
    "wrong_secret": "another-made-up-secret",
    "body": _BODY,
    "no_timestamp": _PAGE,
    "headers": sign(_BODY),
    "external_id": "wamid.made-up-1",
}

ROWS = {"wacloud_deliveries": {"status": "sent"}}
