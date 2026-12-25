"""What the module check uses. Everything here is made up."""

from __future__ import annotations

from .simulator import PAGE, MessengerSimulator, message

_SIM = MessengerSimulator()
_HEADERS, _BODY = _SIM.webhook(message("made up", 1_700_000_000_000))


def sign(body: bytes) -> dict[str, str]:
    """The headers Meta would send with *body*."""
    return _SIM.sign(body)


SIGNED_WEBHOOK = {
    "secret": _SIM.secret,
    "body": _BODY,
    "headers": _HEADERS,
    "no_timestamp": "https://developers.facebook.com/docs/graph-api/webhooks/getting-started",
    "external_id": "made-up-mid-1",
    "external_account_id": PAGE,
}

#: The one row the adapter reads.
ROWS = {"messenger_account_details": {
    "token_ref": "00000000-0000-7000-8000-0000000000aa",
}}
