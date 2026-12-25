"""The signed webhook and rows the module check uses. Meta signs no timestamp."""

from __future__ import annotations

from datetime import datetime, timezone

from .simulator import PHONE_NUMBER_ID, USER, WhatsAppSimulator, message

_SIM = WhatsAppSimulator()
_AT = datetime.fromtimestamp(1_700_000_000, timezone.utc)
#: A message with a field of the wrong type travels with the good one.
_BROKEN = message("made up", number=2, at=_AT)
_BROKEN["messages"][0]["text"] = 7
_HEADERS, _BODY = _SIM.webhook(_BROKEN, message("made up", at=_AT))


def sign(body: bytes) -> dict[str, str]:
    """The headers Meta would send with *body*."""
    return _SIM.sign(body)


SIGNED_WEBHOOK = {
    "secret": _SIM.secret,
    "body": _BODY,
    "headers": _HEADERS,
    "no_timestamp": (
        "https://developers.facebook.com/documentation/business-messaging/whatsapp/"
        "webhooks/create-webhook-endpoint/"),
    "external_id": "wamid.made-up-1",
    "external_account_id": PHONE_NUMBER_ID,
}

#: A business-scoped user id. The check sends here; `person-harbour` is not one.
ADDRESS = USER
ROWS = {"whatsapp_account_details": {"access_token_ref": "00000000-0000-7000-8000-0000000000aa"}}
HTTP_ANSWER = {"status": 200, "body": {"messages": [{"id": "made-up"}]}, "headers": {}}
