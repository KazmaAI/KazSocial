"""The LINE adapter. Signed webhooks in; reply-token or push messages out.

Config keys: ``secret`` (the channel secret, resolved by the host: verify_webhook has no
context and cannot open the vault), ``http``, ``secrets``, ``database``, ``endpoint``
(default loopback), ``allow_private``, ``now`` (a clock for tests).
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from uuid import uuid4

from kazmax.kernel.base import Adapter
from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import ConfigError
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.permit import Permit
from kazmax.modules.conversations.ports import (
    DeletionKind, FloorVerdict, NetworkCapabilities, NetworkDeletion, NetworkFloor, NetworkId,
    NetworkPort, ReceivedInteraction, Visibility,
)
from kazmax.modules.security.ports import (
    OutboundRequest, SecretRef, SignatureEncoding, SignatureScheme, parse_secret_uri,
    verify_signed_request,
)
from kazmax_line_network.kinds import FLOORS, INTAKE, SEND_ACTIONS
from kazmax_line_network.ports import LinePort

#: LINE signs the raw body with the channel secret and sends no timestamp.
SCHEME = SignatureScheme(
    signature_header="x-line-signature",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.BASE64,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)
MAX_TEXT = 5000
#: "Use it within one minute" (Messaging API reference, read 2026-12-22).
REPLY_TOKEN_S = 60
_NETWORK = "line.network"


def _events(body: object) -> tuple[str, list[dict]]:
    """The destination and the events of a webhook body, or nothing."""
    try:
        data = json.loads(bytes(body).decode("utf-8"))  # type: ignore[arg-type]
        destination = data["destination"]
        events = [item for item in data["events"] if isinstance(item, dict)]
    except (ValueError, KeyError, TypeError):
        return "", []
    return (destination, events) if isinstance(destination, str) else ("", [])


def _user(event: dict) -> str:
    """The user id of a one-to-one event. Groups and rooms are not handled."""
    source = event.get("source")
    if not isinstance(source, dict) or source.get("type") != "user":
        return ""
    return str(source.get("userId") or "")


def _when(event: dict) -> datetime:
    return datetime.fromtimestamp(int(event.get("timestamp") or 0) / 1000, timezone.utc)


def utf16_length(text: str) -> int:
    """LINE counts UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2


class LineNetwork(Adapter, NetworkPort, LinePort):
    """Messaging API. Reply tokens and blocks are held in this process only."""

    option_id = "line.network"

    def __init__(self, config: Mapping[str, object] | None = None) -> None:
        super().__init__(config)
        #: (destination, user) -> (reply token, event time in seconds).
        self._tokens: dict[tuple[str, str], tuple[str, float]] = {}
        self._spent: set[str] = set()
        self._blocked: set[tuple[str, str]] = set()

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """Doubles for ``python -m kazmax.testing``. It keeps its own HTTP client."""
        from kazmax_line_network.simulator import check_doubles

        return check_doubles()

    def _now(self) -> float:
        return float(self.config.get("now") or time.time())

    async def verify_webhook(self, headers, body):
        """HMAC-SHA256 of the raw body, base64, in x-line-signature."""
        if not isinstance(headers, Mapping):
            return False
        lowered = {str(key).lower(): value for key, value in headers.items()}
        secret = self.config.get("secret", "")
        return verify_signed_request(SCHEME, secret, lowered, body, now=0, tolerance_s=0)

    async def receive(self, headers, body):
        """Messages, follows and blocks of one-to-one chats. An unsend is not one: see unsent()."""
        del headers
        destination, events = _events(body)
        found = []
        for event in events:
            user = _user(event)
            if not user or event.get("mode") == "standby":
                continue
            kind, external, text = event.get("type"), "", ""
            key = (destination, user)
            if kind == "message":
                message = event.get("message") or {}
                if message.get("type") != "text":
                    continue
                external, text = str(message.get("id") or ""), str(message.get("text") or "")
                name = "line.message"
                self._blocked.discard(key)
            elif kind == "follow":
                external, name = str(event.get("webhookEventId") or ""), "line.follow"
                self._blocked.discard(key)
            elif kind == "unfollow":
                external, name = str(event.get("webhookEventId") or ""), "line.unfollow"
                self._blocked.add(key)
                self._tokens.pop(key, None)
            else:
                continue
            token = event.get("replyToken")
            if isinstance(token, str) and token and token not in self._spent:
                self._tokens[key] = (token, int(event.get("timestamp") or 0) / 1000)
            if not external:
                continue
            found.append(ReceivedInteraction(
                network=NetworkId(_NETWORK), external_account_id=destination, kind=name,
                external_id=external, external_user_id=user, occurred_at=_when(event),
                visibility=Visibility.PRIVATE, text=text, conversation_external_id=user,
            ))
        return tuple(found)

    def unsent(self, body: bytes) -> tuple[tuple[str, NetworkDeletion], ...]:
        """(destination, deletion) for each unsend. The host must record it: intake cannot."""
        destination, events = _events(body)
        found = []
        for event in events:
            unsend = event.get("unsend")
            if event.get("type") != "unsend" or not isinstance(unsend, dict):
                continue
            message_id = str(unsend.get("messageId") or "")
            if message_id:
                found.append((destination, NetworkDeletion(DeletionKind.CONTENT, message_id, _when(event))))
        return tuple(found)

    async def accept_challenge(self, query):
        del query
        return None

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId(_NETWORK), private_messages=True, deletes=False,
            reply_window=False, max_text_length=MAX_TEXT, extras={"intake": INTAKE},
        )

    async def floors(self, ctx):
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, SEND_ACTIONS, item.notes) for item in FLOORS
        )

    async def check(self, ctx, proposed):
        del ctx
        answers = {
            "line.floor.answer_only": (
                proposed is not None and proposed.interaction_id is not None
                and proposed.person_id is not None,
                Bilingual("Only an answer to a person who wrote.", "الرد فقط على من كتب."),
            ),
            "line.floor.text_length": (
                proposed is not None and 0 < utf16_length(proposed.text) <= MAX_TEXT,
                Bilingual("The text is empty or over 5000.", "النص فارغ أو يتجاوز 5000."),
            ),
        }
        return tuple(
            FloorVerdict(item.id, answers[item.id][0], None if answers[item.id][0] else answers[item.id][1])
            for item in FLOORS
        )

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        """One request: the reply token while it lives, otherwise a push. Never two, never a retry."""
        effect = uuid4()

        def answer(outcome, detail="", external=None):
            return EffectResult(outcome=outcome, effect_id=effect, external_id=external, detail=detail)

        if not isinstance(permit, Permit) or ctx is None or not any(
            permit.allows(ctx.tenant_id, action, _NETWORK, str(account_id), datetime.now(timezone.utc))
            for action in SEND_ACTIONS
        ):
            return answer(Outcome.REFUSED, "no permit covers this send")
        user, text = str(conversation_external_id or ""), str(getattr(content, "text", ""))
        if not user or not 0 < utf16_length(text) <= MAX_TEXT:
            return answer(Outcome.REFUSED, "no recipient, or text outside 1..5000")
        found = await self._account(ctx, account_id)
        if found is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        destination, token = found
        key = (destination, user)
        if key in self._blocked:
            return answer(Outcome.REFUSED, "the person blocked the account")
        payload: dict[str, object] = {"messages": [{"type": "text", "text": text}]}
        held = self._tokens.pop(key, None)
        if held is not None and self._now() - held[1] < REPLY_TOKEN_S:
            path, payload["replyToken"] = "reply", held[0]
            self._spent.add(held[0])
        else:
            path, payload["to"] = "push", user
        endpoint = str(self.config.get("endpoint") or "http://127.0.0.1:9").rstrip("/")
        local = endpoint.startswith("http://127.0.0.1")
        request = OutboundRequest(
            method="POST", url=f"{endpoint}/v2/bot/message/{path}",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            allow_http=local, allow_private=local or bool(self.config.get("allow_private")),
        )
        try:
            response = await self.config["http"].request(ctx, request)
        except (ConfigError, TimeoutError, OSError) as exc:
            return answer(Outcome.UNKNOWN, f"{path}: {type(exc).__name__}")
        status = getattr(response, "status", 0)
        if 200 <= status < 300:
            try:
                sent = str(json.loads(response.body)["sentMessages"][0]["id"])
            except (ValueError, KeyError, IndexError, TypeError):
                sent = None
            return answer(Outcome.DONE, path, sent)
        if 400 <= status < 500:
            return answer(Outcome.REFUSED, f"{path}: status {status}")
        return answer(Outcome.UNKNOWN, f"{path}: status {status}")

    async def _account(self, ctx, account_id) -> tuple[str, str] | None:
        """(destination, access token) of one account, or None."""
        database, store = self.config.get("database"), self.config.get("secrets")
        if database is None or store is None:
            return None

        async def work(session):
            return await session.fetch_all(
                "select a.external_id, l.access_token_ref from line_accounts l "
                "join conv_accounts a on a.tenant_id = l.tenant_id and a.id = l.account_id "
                "where l.tenant_id = %s and l.account_id = %s",
                (ctx.tenant_id, account_id),
            )

        rows = await database.transaction(ctx, work)
        if not rows:
            return None
        ref = parse_secret_uri(f"secret://{rows[0]['access_token_ref']}")
        if not isinstance(ref, SecretRef):
            return None
        value = await store.resolve(ctx, ref)
        return str(rows[0]["external_id"]), value.reveal()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        del ctx, permit, account_id, content
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        del ctx, permit, account_id, in_reply_to_external_id, content
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        del ctx, account_id, external_id
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        del ctx, permit, account_id, external_id
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        del ctx, account_id, since
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()
