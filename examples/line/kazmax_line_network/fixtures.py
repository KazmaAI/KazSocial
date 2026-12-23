"""The signed webhook the check uses. LINE sends no timestamp."""

from __future__ import annotations

from kazmax_line_network.simulator import LineSimulator, message

_SIM = LineSimulator("made-up-channel-secret")
_HEADERS, _BODY = _SIM.webhook(message("made up", 1_700_000_000_000))


def sign(body: bytes) -> dict[str, str]:
    """The headers LINE would send with *body*."""
    return _SIM.sign(body)


SIGNED_WEBHOOK = {
    "secret": _SIM.secret,
    "body": _BODY,
    "headers": _HEADERS,
    "no_timestamp": "https://developers.line.biz/en/docs/messaging-api/verify-webhook-signature/",
    "external_id": "made-up-message-1",
}
