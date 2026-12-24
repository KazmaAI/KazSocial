"""The signed webhook the check uses once ``verify_webhook`` is wired.

The check asks for it only when ``INTAKE`` is ``webhook``; this starter polls.
``secret``, ``body`` and ``headers`` are required. ``timestamp`` is the
clock in whole epoch seconds; one that sends none sets ``no_timestamp`` to the page
that says so. ``wrong_secret`` is another well-formed secret.
``no_body_binding`` is the page that says the body is not signed.
``external_id`` must come back from ``receive``, and a wired webhook network
names in ``external_account_id`` the account that item is for.

``sign`` signs any body as the platform would, with the secret and timestamp
above. A wired webhook network must have it: the check signs malformed bodies
and hands them to ``receive``. Replace the made-up scheme with your
platform's.
"""

from __future__ import annotations

import hashlib
import hmac

_SECRET = "place-secret"
_TIMESTAMP = "1700000000"
_BODY = b'{"id": "made-up-1"}'


def sign(body: bytes) -> dict[str, str]:
    """The headers the platform would send with *body*."""
    digest = hmac.new(_SECRET.encode(), _TIMESTAMP.encode() + b"." + body, hashlib.sha256)
    return {"x-place-signature": digest.hexdigest(), "x-place-timestamp": _TIMESTAMP}


SIGNED_WEBHOOK = {
    "secret": _SECRET,
    "wrong_secret": "place-other",
    "body": _BODY,
    "timestamp": _TIMESTAMP,
    "headers": sign(_BODY),
    "external_id": "made-up-1",
    # The account the body names, by its id on the platform.
    "external_account_id": "made-up-account",
}
