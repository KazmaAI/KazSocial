"""A stand-in for the Bot API. It is an HTTP client that opens no socket."""

from __future__ import annotations

import json

from kazmax.kernel.errors import ConfigError
from kazmax.modules.security.ports import OutboundResponse


class TelegramSimulator:
    """Builds made-up updates and records what a bot sends.

    Give it to the adapter as ``http``. ``fail_next`` is ``"rate_limit"``,
    ``"no_answer"`` or ``"blocked"`` and applies to one send.
    """

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.attempts = 0
        self.fail_next = ""
        self._update = 0

    async def request(self, ctx: object, request) -> OutboundResponse:
        del ctx
        self.attempts += 1
        failure, self.fail_next = self.fail_next, ""
        if failure == "no_answer":
            raise ConfigError("timed out")
        if failure == "rate_limit":
            return self._reply(429, {"ok": False, "error_code": 429,
                                     "parameters": {"retry_after": 5}})
        if failure == "blocked":
            return self._reply(403, {"ok": False, "error_code": 403,
                                     "description": "Forbidden: bot was blocked by the user"})
        payload = json.loads(request.body)
        payload["bot_path"] = request.url.split("/bot", 1)[1]
        self.sent.append(payload)
        return self._reply(200, {"ok": True, "result": {"message_id": 1000 + len(self.sent)}})

    @staticmethod
    def _reply(status: int, body: dict) -> OutboundResponse:
        return OutboundResponse(status=status, headers={}, body=json.dumps(body).encode())

    # -- updates, as Telegram would post them ------------------------------

    def _body(self, key: str, value: dict) -> bytes:
        self._update += 1
        return json.dumps({"update_id": self._update, key: value}).encode()

    @staticmethod
    def _person(user: int) -> dict:
        return {"id": user, "is_bot": False, "first_name": "Made Up"}

    def message(self, user: int, number: int, text: str, *, date: int = 1700000000,
                edit_date: int | None = None) -> bytes:
        value = {"message_id": number, "date": date, "chat": {"id": user, "type": "private"},
                 "from": self._person(user), "text": text}
        if edit_date is None:
            return self._body("message", value)
        return self._body("edited_message", {**value, "edit_date": edit_date})

    def membership(self, user: int, status: str, *, date: int) -> bytes:
        """``kicked`` is a block, ``member`` an unblock."""
        return self._body("my_chat_member", {
            "chat": {"id": user, "type": "private"}, "from": self._person(user), "date": date,
            "old_chat_member": {"status": "member" if status == "kicked" else "kicked"},
            "new_chat_member": {"status": status},
        })
