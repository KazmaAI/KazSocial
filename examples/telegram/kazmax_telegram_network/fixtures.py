"""What the module check needs: a webhook, a stored row and a platform answer.

Telegram sends the secret itself in a header. It signs no body and sends no
timestamp: https://core.telegram.org/bots/api#setwebhook. All content is made up.
"""

from __future__ import annotations

_PAGE = "https://core.telegram.org/bots/api#setwebhook"
_SECRET = "700001_made-up-secret"
_BODY = (
    b'{"update_id": 1, "message": {"message_id": 1, "date": 1700000000, '
    b'"chat": {"id": 555, "type": "private"}, '
    b'"from": {"id": 555, "is_bot": false, "first_name": "Made Up"}, "text": "hello"}}'
)


def sign(body: bytes) -> dict[str, str]:
    """The headers Telegram would send with any body."""
    del body
    return {"x-telegram-bot-api-secret-token": _SECRET}


SIGNED_WEBHOOK = {
    "secret": _SECRET,
    "wrong_secret": "700001_another-secret",
    "body": _BODY,
    "headers": sign(_BODY),
    "no_timestamp": _PAGE,
    "no_body_binding": _PAGE,
    "external_id": "555:1",
}

ROWS = {"telegram_bots": {"token_ref": "00000000-0000-7000-8000-0000000000aa"}}

HTTP_ANSWER = {"status": 200, "body": {"ok": True, "result": {"message_id": 2}}, "headers": {}}
