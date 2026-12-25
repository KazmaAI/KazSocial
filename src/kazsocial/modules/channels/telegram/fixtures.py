"""The signed webhook the check proves for Telegram.

Telegram sends the secret in one header and does not sign the body or send a
time. The page is setWebhook's ``secret_token`` (read 17 Dec 2026).
"""

from __future__ import annotations

import json
from types import SimpleNamespace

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

#: One made-up answer holding what every call reads: a sent message, a private
#: chat, a forum topic and a file's path.
_ANSWER = {"ok": True, "result": {
    "message_id": 1, "id": 1, "type": "private", "first_name": "harbour",
    "message_thread_id": 2, "file_path": "documents/made-up.bin",
}}


class _CheckHttp:
    """Stands in for Telegram in the check. It opens no socket."""

    async def request(self, ctx, request):
        del ctx
        # A file is fetched from another address than the methods, and is small.
        body = b"made-up" if "/file/bot" in request.url else json.dumps(_ANSWER).encode()
        return SimpleNamespace(status=200, headers={}, body=body)


def check_doubles() -> dict[str, object]:
    return {"http": _CheckHttp()}
