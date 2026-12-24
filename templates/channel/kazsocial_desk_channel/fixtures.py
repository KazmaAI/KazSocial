"""The signed webhook the check uses once ``verify_webhook`` is wired.

``timestamp`` is the platform's clock in whole epoch seconds. Without one set
``no_timestamp`` to the page that says so, and the check does not ask for a
stale refusal. ``wrong_secret`` is another well-formed secret: appending
``x`` is not hex or base64. ``no_body_binding`` is the page that says the
body is not signed, as a shared token is not. Without that page an altered
body must be refused.
"""

from __future__ import annotations

SIGNED_WEBHOOK = {
    "secret": "desk-secret",
    "wrong_secret": "desk-other",
    "body": b'{"id": "made-up-1"}',
    "timestamp": "1700000000",
    "headers": {"x-desk-signature": "00", "x-desk-timestamp": "1700000000"},
    "external_id": "made-up-1",
}
