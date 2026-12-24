"""The signed webhook the check uses. LINE sends no timestamp."""

from __future__ import annotations

import json

from kazsocial_line_network.simulator import LineSimulator, message

_SIM = LineSimulator("made-up-channel-secret")
#: Two events with a field of the wrong type travel with the good one. Each is
#: dropped alone, and the check still reads the good one.
_NO_TEXT = message("made up", 1_700_000_000_000, number=2)
_NO_TEXT["message"]["text"] = 7
_NO_KIND = message("made up", 1_700_000_000_000, number=3)
_NO_KIND["type"] = []
_HEADERS, _BODY = _SIM.webhook(_NO_TEXT, message("made up", 1_700_000_000_000), _NO_KIND)


def sign(body: bytes) -> dict[str, str]:
    """The headers LINE would send with *body*."""
    return _SIM.sign(body)


SIGNED_WEBHOOK = {
    "secret": _SIM.secret,
    "body": _BODY,
    "headers": _HEADERS,
    "no_timestamp": "https://developers.line.biz/en/docs/messaging-api/verify-webhook-signature/",
    "external_id": "made-up-message-1",
    "external_account_id": json.loads(_BODY)["destination"],
}
