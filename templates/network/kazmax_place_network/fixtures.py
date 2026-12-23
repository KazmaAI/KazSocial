"""The signed webhook the check uses once ``verify_webhook`` is wired.

The check asks for it only when ``INTAKE`` is ``webhook``; this starter polls.
``secret``, ``body`` and ``headers`` are required. ``timestamp`` is the
platform's clock; a platform that sends none sets ``no_timestamp`` to the page
that says so. ``wrong_secret`` is another well-formed secret.
``no_body_binding`` is the page that says the body is not signed.
``external_id`` must come back from ``receive``. Replace these made-up values
with a request your own simulator signs.
"""

from __future__ import annotations

SIGNED_WEBHOOK = {
    "secret": "place-secret",
    "wrong_secret": "place-other",
    "body": b'{"id": "made-up-1"}',
    "timestamp": "1700000000",
    "headers": {"x-place-signature": "00", "x-place-timestamp": "1700000000"},
    "external_id": "made-up-1",
}
