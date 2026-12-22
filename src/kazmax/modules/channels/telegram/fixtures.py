"""The signed webhook the check proves for Telegram.

Telegram sends the secret in one header and does not sign the body or send a
time. The page is setWebhook's ``secret_token`` (read 17 Dec 2026).
"""

from __future__ import annotations

_SECRET = "harbour-token"
_OTHER = "harbour-other"

SIGNED_WEBHOOK = {
    "secret": _SECRET,
    "wrong_secret": _OTHER,
    "body": (
        b'{"update_id":1,"message":{"message_id":7,"text":"hello",'
        b'"chat":{"id":1},"from":{"id":2}}}'
    ),
    "headers": {"X-Telegram-Bot-Api-Secret-Token": _SECRET},
    "no_timestamp": "https://core.telegram.org/bots/api#setwebhook",
    "no_body_binding": "https://core.telegram.org/bots/api#setwebhook",
    "external_id": "7",
}
