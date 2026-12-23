"""An in-memory LINE: it signs made-up webhooks and records what would be sent. No socket."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

from kazmax.modules.security.ports import OutboundResponse, SecretValue

DESTINATION = "Umadeupbot"
USER = "Umadeupuser"


class LineSimulator:
    """Stands in for HttpClientPort and for the platform that calls the webhook."""

    def __init__(self, secret: str = "made-up-channel-secret") -> None:
        self.secret = secret
        self.requests: list[object] = []
        self.status = 200
        self._used: set[str] = set()

    def webhook(self, *events: dict) -> tuple[dict[str, str], bytes]:
        """Headers and body, signed as LINE signs: base64 HMAC-SHA256 of the raw body."""
        body = json.dumps({"destination": DESTINATION, "events": list(events)}).encode("utf-8")
        digest = hmac.new(self.secret.encode("utf-8"), body, hashlib.sha256).digest()
        return {"x-line-signature": base64.b64encode(digest).decode("ascii")}, body

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        """A reply token works once. A push is accepted."""
        del ctx
        self.requests.append(request)
        token = json.loads(request.body).get("replyToken")  # type: ignore[attr-defined]
        status = self.status
        if token is not None:
            status = 400 if token in self._used else status
            self._used.add(token)
        body = json.dumps({"sentMessages": [{"id": f"sent-{len(self.requests)}"}]}).encode()
        return OutboundResponse(status=status, headers={}, body=body if status == 200 else b"{}")


def _event(kind: str, at_ms: int, number: int, **extra: object) -> dict:
    return {"type": kind, "mode": "active", "timestamp": at_ms, "webhookEventId": f"made-up-event-{number}",
            "source": {"type": "user", "userId": USER},
            "deliveryContext": {"isRedelivery": False}, **extra}


def message(text: str, at_ms: int, number: int = 1) -> dict:
    return _event("message", at_ms, number, replyToken=f"made-up-token-{number}",
                  message={"type": "text", "id": f"made-up-message-{number}", "text": text})


def unsend(message_id: str, at_ms: int, number: int = 2) -> dict:
    return _event("unsend", at_ms, number, unsend={"messageId": message_id})


def follow(at_ms: int, number: int = 3) -> dict:
    return _event("follow", at_ms, number, replyToken=f"made-up-token-{number}",
                  follow={"isUnblocked": False})


def unfollow(at_ms: int, number: int = 4) -> dict:
    return _event("unfollow", at_ms, number)


def check_doubles() -> dict[str, object]:
    """A vault and a one-row database for the module check. Nothing is real."""

    class Vault:
        async def resolve(self, ctx: object, ref: object) -> SecretValue:
            del ctx, ref
            return SecretValue("made-up-access-token")

    class Database:
        async def transaction(self, ctx: object, work: object) -> object:
            del ctx

            class Session:
                async def fetch_all(self, sql: str, args: object = ()) -> list[dict[str, str]]:
                    del sql, args
                    return [{"external_id": DESTINATION,
                             "access_token_ref": "00000000-0000-7000-8000-0000000000aa"}]

                async def fetch_value(self, sql: str, args: object = ()) -> bool:
                    del sql, args
                    return True

            return await work(Session())  # type: ignore[operator]

    return {"secrets": Vault(), "database": Database()}
