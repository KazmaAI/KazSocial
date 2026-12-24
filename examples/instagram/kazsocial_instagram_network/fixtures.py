"""Made-up values for the module check. The signature is made by KazSocial's own signer."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.modules.security.ports import sign_request_headers
from kazsocial_instagram_network.adapters.network import SCHEME

_SECRET = "made-up-app-secret"
_BODY = (
    b'{"object":"instagram","entry":[{"id":"made-up-account","time":1700000000,"messaging":['
    b'{"sender":{"id":"made-up-user"},"recipient":{"id":"made-up-account"},'
    b'"timestamp":1700000000000,"message":{"mid":"made-up-1","text":"hello"}}]}]}'
)


def sign(body: bytes) -> dict[str, str]:
    """The headers Meta would send with *body*."""
    return sign_request_headers(
        SCHEME, _SECRET, body, message_id="made-up",
        timestamp=datetime.fromtimestamp(1700000000, timezone.utc))


SIGNED_WEBHOOK = {
    "secret": _SECRET,
    "wrong_secret": "made-up-other-secret",
    "body": _BODY,
    "headers": sign(_BODY),
    "no_timestamp": "https://developers.facebook.com/documentation/instagram-platform/webhooks/setup",
    "external_id": "made-up-1",
    "external_account_id": "made-up-account",
}

ROWS = {"igdm_tokens": {"token_ref": "00000000-0000-7000-8000-0000000000aa"}}

HTTP_ANSWER = {"status": 200, "body": {"id": "made-up", "message_id": "made-up"}, "headers": {}}
