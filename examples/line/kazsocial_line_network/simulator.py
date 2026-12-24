"""An in-memory LINE: it signs made-up webhooks and records what would be sent. No socket."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

from kazsocial.modules.security.ports import OutboundResponse, SecretValue

DESTINATION = "Umadeupbot"
USER = "Umadeupuser"
#: The message of a 429 for a rate limit, as LINE's page on handling 429 gives it.
RATE_LIMITED = "The API rate limit has been exceeded. Try again later."


class LineSimulator:
    """Stands in for HttpClientPort and for the platform that calls the webhook."""

    def __init__(self, secret: str = "made-up-channel-secret") -> None:
        self.secret = secret
        self.requests: list[object] = []
        #: The recipient (or reply token) of each request that was accepted.
        self.accepted: list[str] = []
        #: How many of the next requests answer 429 for a rate limit.
        self.rate_limited = 0
        self.status = 200
        self.message_text = ""
        self._used: set[str] = set()
        #: Reply tokens LINE no longer takes, though they were never used.
        self.lapsed: set[str] = set()

    def sign(self, body: bytes, secret: str | None = None) -> dict[str, str]:
        """As LINE signs: base64 HMAC-SHA256 of the raw body, no timestamp."""
        digest = hmac.new((secret or self.secret).encode(), body, hashlib.sha256).digest()
        return {"x-line-signature": base64.b64encode(digest).decode("ascii")}

    def webhook(
        self, *events: dict, destination: str = DESTINATION, secret: str | None = None,
    ) -> tuple[dict[str, str], bytes]:
        """Headers and body of one delivery."""
        body = json.dumps({"destination": destination, "events": list(events)}).encode("utf-8")
        return self.sign(body, secret), body

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        """A reply token works once. A push is accepted."""
        del ctx
        self.requests.append(request)
        sent = json.loads(request.body)  # type: ignore[attr-defined]
        token = sent.get("replyToken")
        if self.rate_limited:
            self.rate_limited -= 1
            return _answer(429, {"message": RATE_LIMITED})
        if self.status != 200:
            return _answer(self.status, {"message": self.message_text})
        if token is not None:
            if token in self._used or token in self.lapsed:
                return _answer(400, {"message": "Invalid reply token"})
            self._used.add(token)
        self.accepted.append(token or sent["to"])
        return _answer(200, {"sentMessages": [{"id": f"sent-{len(self.requests)}"}]})


def _answer(status: int, body: dict) -> OutboundResponse:
    return OutboundResponse(status=status, headers={}, body=json.dumps(body).encode())


def _event(kind: str, at_ms: int, number: int, user: str, **extra: object) -> dict:
    return {"type": kind, "mode": "active", "timestamp": at_ms,
            "webhookEventId": f"made-up-event-{number}",
            "source": {"type": "user", "userId": user},
            "deliveryContext": {"isRedelivery": False}, **extra}


def message(text: str, at_ms: int, number: int = 1, user: str = USER) -> dict:
    return _event("message", at_ms, number, user, replyToken=f"made-up-token-{number}",
                  message={"type": "text", "id": f"made-up-message-{number}", "text": text})


def unsend(message_id: str, at_ms: int, number: int = 2, user: str = USER) -> dict:
    return _event("unsend", at_ms, number, user, unsend={"messageId": message_id})


def follow(at_ms: int, number: int = 3, user: str = USER) -> dict:
    return _event("follow", at_ms, number, user, replyToken=f"made-up-token-{number}",
                  follow={"isUnblocked": True})


def unfollow(at_ms: int, number: int = 4, user: str = USER) -> dict:
    return _event("unfollow", at_ms, number, user)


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
                    return [{"access_token_ref": "00000000-0000-7000-8000-0000000000aa"}]

                async def fetch_value(self, sql: str, args: object = ()) -> bool:
                    del sql, args
                    return True

                async def execute(self, sql: str, args: object = ()) -> None:
                    del sql, args

            return await work(Session())  # type: ignore[operator]

    return {"secrets": Vault(), "database": Database()}
