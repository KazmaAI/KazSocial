"""Matrix Client-Server API: direct, unencrypted rooms.

Every request goes through ``config["http"]``. The cursor is JSON:
``s`` the ``next_batch`` token, ``f`` the time in milliseconds before which a
message is history and is not answered, ``h`` the newest time seen.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from uuid import uuid4

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.modules.conversations.ports import (
    EventEffect, FetchResult, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId,
    NetworkPort, ReceivedInteraction, Visibility,
)
from kazsocial.modules.security.ports import OutboundRequest, parse_secret_uri
from kazsocial_matrix_network.kinds import FLOORS, INTAKE
from kazsocial_matrix_network.ports import MatrixPort

_LOG = logging.getLogger(__name__)
_NETWORK = NetworkId("matrix.network")
_API = "/_matrix/client/v3"
_KIND = "matrix.private_note"
_SEND = "conversations.send_private"
#: A whole event may not pass 65,536 bytes; this leaves room for its envelope.
_MAX_BODY = 60_000


def _read_failed(detail: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(
        f"The homeserver read failed ({detail}). تعذّرت القراءة من الخادم.",
        reason="could_not_tell",
    )


def _json(response) -> dict:
    try:
        value = json.loads(response.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _rate_limit(response) -> RefusedBeforeEffect:
    headers = {str(k).lower(): v for k, v in response.headers.items()}
    try:
        wait = float(headers["retry-after"])
    except (KeyError, ValueError):
        ms = _json(response).get("retry_after_ms")
        wait = ms / 1000 if isinstance(ms, (int, float)) else 60.0
    return RefusedBeforeEffect(
        "The homeserver asks to wait. يطلب الخادم الانتظار.",
        reason="rate_limited",
        not_before=datetime.now(timezone.utc) + timedelta(seconds=max(1.0, wait)),
    )


def _at(event: dict) -> datetime:
    return datetime.fromtimestamp(event.get("origin_server_ts", 0) / 1000, tz=timezone.utc)


class _Session:
    """One account's address and token, for one call."""

    def __init__(self, adapter, ctx, base: str, token: str) -> None:
        self.adapter, self.ctx, self.base, self._token = adapter, ctx, base.rstrip("/"), token

    async def call(self, method: str, path: str, query: dict | None = None, body: dict | None = None):
        url = self.base + _API + path + (("?" + urlencode(query)) if query else "")
        allow_private = bool(self.adapter.config.get("allow_private", False))
        headers = {"authorization": f"Bearer {self._token}"}
        data = None
        if body is not None:
            headers["content-type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode()
        return await self.adapter.config["http"].request(self.ctx, OutboundRequest(
            method=method, url=url, headers=headers, body=data,
            timeout_s=float(self.adapter.config.get("timeout_s", 30.0)),
            allow_private=allow_private,
            allow_http=allow_private and url.startswith("http://"),
        ))

    async def read(self, path: str, query: dict | None = None, *, missing_ok: bool = False):
        """A GET that answered 200, or None for a 404 when that is an answer."""
        try:
            response = await self.call("GET", path, query)
        except ConfigError as exc:
            raise _read_failed("no answer") from exc
        if response.status == 429:
            raise _rate_limit(response)
        if response.status == 404 and missing_ok:
            return None
        if response.status != 200:
            raise _read_failed(f"status {response.status}")
        return _json(response)

    async def members(self, room: str) -> dict:
        found = await self.read(f"/rooms/{quote(room, safe='')}/joined_members")
        joined = found.get("joined")
        return joined if isinstance(joined, dict) else {}

    async def encrypted(self, room: str) -> bool:
        path = f"/rooms/{quote(room, safe='')}/state/m.room.encryption"
        found = await self.read(path, missing_ok=True)
        return found is not None and "algorithm" in found


class MatrixNetwork(Adapter, NetworkPort, MatrixPort):
    """One organisation's accounts on any number of homeservers."""

    option_id = "matrix.network"
    runtime_needs = {"store": ("get_account",)}
    EVENT_EFFECTS = {
        "matrix.redacted": EventEffect.DELETES,
        # There is no "left the conversation" effect. Blocks is the nearest: what
        # waits for this person is not sent, until they write again.
        "matrix.left": EventEffect.BLOCKS,
    }
    UNBLOCKING_KINDS = frozenset({_KIND})

    # -- credentials ---------------------------------------------------------

    async def save_token_ref(self, ctx, account_id, token_ref):
        ref = str(token_ref).removeprefix("secret://")

        async def work(session):
            await session.execute(
                "insert into matrix_tokens (id, tenant_id, account_id, token_ref) "
                "values (%s, %s, %s, %s) on conflict (tenant_id, account_id) "
                "do update set token_ref = excluded.token_ref",
                (uuid4(), ctx.tenant_id, account_id, ref),
            )

        await self.config["database"].transaction(ctx, work)

    async def _session(self, ctx, account_id) -> _Session:
        async def work(session):
            row = await session.fetch_one(
                "select token_ref from matrix_tokens where account_id = %s", (account_id,))
            return None if row is None else row["token_ref"]

        ref = await self.config["database"].transaction(ctx, work)
        if ref is None:
            raise RefusedBeforeEffect(
                "No credentials for this account. لا بيانات اعتماد لهذا الحساب.",
                reason="no_token",
            )
        secret = await self.config["secrets"].resolve(ctx, parse_secret_uri(f"secret://{ref}"))
        value = secret.reveal()
        base, token = str(self.config.get("base_url", "")), value
        if value.startswith("{"):
            held = json.loads(value)
            base, token = held["homeserver"], held["token"]
        if not base:
            raise RefusedBeforeEffect(
                "No homeserver address. لا عنوان للخادم.", reason="no_homeserver")
        return _Session(self, ctx, base, token)

    # -- intake --------------------------------------------------------------

    async def fetch_new(self, ctx, account_id, cursor):
        account = await self.config["store"].get_account(ctx, account_id)
        me = account.external_id
        session = await self._session(ctx, account_id)
        state = self._cursor(cursor)
        since = state["s"]
        response = await self._sync(session, since)
        if response.status == 400 and since:
            # The token is no longer accepted. Start again, answering only what
            # is newer than the newest message already seen.
            _LOG.warning("matrix sync token refused; starting again")
            since, state = None, {"s": None, "f": state["h"], "h": state["h"]}
            response = await self._sync(session, None)
        if response.status == 429:
            raise _rate_limit(response)
        if response.status == 401:
            raise RefusedBeforeEffect(
                "The access token was refused; sign the account in again. "
                "رُفض رمز الوصول؛ سجّل دخول الحساب من جديد.",
                reason="needs_reauth",
            )
        if response.status != 200:
            raise _read_failed(f"status {response.status}")
        data = _json(response)
        next_batch = data.get("next_batch")
        if not isinstance(next_batch, str):
            raise _read_failed("no next_batch")
        rooms = data.get("rooms") or {}

        for room, invite in (rooms.get("invite") or {}).items():
            await self._accept(session, me, room, invite)

        found: list[ReceivedInteraction] = []
        for room, joined in (rooms.get("join") or {}).items():
            timeline = joined.get("timeline") or {}
            events = list(timeline.get("events") or ())
            if timeline.get("limited") and timeline.get("prev_batch") and state["f"] is not None:
                events = await self._gap(session, room, timeline["prev_batch"], since, state["f"]) + events
            found.extend(await self._read_room(session, account, room, events, state))
        state["s"] = next_batch
        if state["f"] is None:  # the first sync: everything in it is history
            # The homeserver's own times where it showed any, since our clock
            # and its clock may differ. Otherwise five minutes of allowance.
            seen = max((
                event.get("origin_server_ts", 0)
                for joined in (rooms.get("join") or {}).values()
                for event in (joined.get("timeline") or {}).get("events") or ()
            ), default=int(time.time() * 1000) - 300_000)
            state["f"] = state["h"] = seen
        return FetchResult(interactions=tuple(found), cursor=json.dumps(state))

    @staticmethod
    def _cursor(cursor) -> dict:
        if cursor is None:
            return {"s": None, "f": None, "h": None}
        try:
            held = json.loads(cursor)
            return {"s": held["s"], "f": held["f"], "h": held["h"]}
        except (ValueError, KeyError, TypeError):
            return {"s": cursor, "f": 0, "h": 0}

    async def _sync(self, session, since):
        query = {
            "timeout": "0",
            "filter": json.dumps({"room": {"timeline": {"limit": 50}}}),
        }
        if since:
            query["since"] = since
        try:
            return await session.call("GET", "/sync", query)
        except ConfigError as exc:
            raise _read_failed("no answer") from exc

    async def _accept(self, session, me, room, invite) -> None:
        """Join a direct, unencrypted room a person opened with the account."""
        events = ((invite.get("invite_state") or {}).get("events")) or ()
        direct = any(
            e.get("type") == "m.room.member" and e.get("state_key") == me
            and (e.get("content") or {}).get("is_direct") is True
            for e in events)
        if not direct or any(e.get("type") == "m.room.encryption" for e in events):
            return
        try:
            response = await session.call("POST", f"/join/{quote(room, safe='')}", body={})
        except ConfigError as exc:
            raise _read_failed("no answer to join") from exc
        if response.status == 429:
            raise _rate_limit(response)
        # A refused join (the person withdrew the invite) is not a poll failure.

    async def _gap(self, session, room, prev_batch, since, floor) -> list:
        """The events a limited timeline left out, oldest first."""
        older: list = []
        start = prev_batch
        for _ in range(20):
            query = {"dir": "b", "from": start, "limit": "100"}
            if since:
                query["to"] = since
            page = await session.read(f"/rooms/{quote(room, safe='')}/messages", query)
            chunk = page.get("chunk") or []
            older.extend(chunk)
            start = page.get("end")
            if not start or not chunk or chunk[-1].get("origin_server_ts", 0) <= floor:
                return older[::-1]
        _LOG.warning("matrix gap longer than 2000 events; the oldest were not read")
        return older[::-1]

    async def _read_room(self, session, account, room, events, state) -> list:
        me = account.external_id
        found: list[ReceivedInteraction] = []
        members: dict | None = None
        encrypted: bool | None = None

        def item(event, kind, external_id, **more):
            return ReceivedInteraction(
                network=_NETWORK, external_account_id=me, kind=kind, external_id=external_id,
                external_user_id=more.pop("user", event.get("sender", "")),
                occurred_at=_at(event), visibility=Visibility.PRIVATE, **more)

        for event in events:
            kind = event.get("type")
            content = event.get("content") or {}
            sender = event.get("sender", "")
            ts = event.get("origin_server_ts", 0)
            if state["h"] is not None:
                state["h"] = max(state["h"], ts)
            if kind == "m.room.redaction":
                target = content.get("redacts") or event.get("redacts")  # v11, or older
                if target:
                    found.append(item(event, "matrix.redacted", target))
                continue
            floor = state["f"]
            if floor is None or ts <= floor:
                continue
            if kind == "m.room.member":
                gone = event.get("state_key", "")
                if content.get("membership") in ("leave", "ban") and gone and gone != me:
                    found.append(item(event, "matrix.left", event["event_id"], user=gone))
                continue
            if sender == me:
                continue
            if kind == "m.room.encrypted":
                _LOG.warning("matrix: a message in an encrypted room was not read (not supported)")
                continue
            if kind != "m.room.message":
                continue
            relates = content.get("m.relates_to") or {}
            edit = relates.get("rel_type") == "m.replace"
            body = (content.get("m.new_content") or {}) if edit else content
            # m.notice is another program: never answered.
            if body.get("msgtype") != "m.text" or not isinstance(body.get("body"), str):
                continue
            if members is None:
                members = await session.members(room)
                encrypted = await session.encrypted(room)
            if encrypted or set(members) != {me, sender}:
                continue
            text = body["body"]
            reply_to = (relates.get("m.in_reply_to") or {}).get("event_id")
            if reply_to and not edit and text.startswith("> "):
                # The old rich-reply fallback quotes the other message.
                text = text.split("\n\n", 1)[-1]
            name = (members.get(sender) or {}).get("display_name") or ""
            found.append(item(
                event, _KIND, relates.get("event_id") if edit else event["event_id"],
                text=text, handle=sender, display_name=name,
                conversation_external_id=room,
                in_reply_to_external_id=None if edit else reply_to,
                edited_at=_at(event) if edit else None,
            ))
        return found

    # -- sending -------------------------------------------------------------

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        effect = (content.extras or {}).get("effect_id") or uuid4()
        effect_id = effect

        def result(outcome, external_id=None, detail=""):
            return EffectResult(
                outcome=outcome, effect_id=effect_id, external_id=external_id, detail=detail)

        if permit is None or not hasattr(permit, "allows") or not permit.allows(
                ctx.tenant_id, _SEND, "matrix.network", str(account_id),
                datetime.now(timezone.utc)):
            return result(Outcome.REFUSED, detail="permit does not cover this send")
        body = {"msgtype": "m.notice", "body": content.text}
        if len(json.dumps(body, ensure_ascii=False).encode()) > _MAX_BODY:
            return result(Outcome.REFUSED, detail="too long for one event")
        session = await self._session(ctx, account_id)
        room = str(conversation_external_id)
        if await session.encrypted(room):
            return result(Outcome.REFUSED, detail="end-to-end encrypted rooms are not supported")
        if len(await session.members(room)) != 2:
            return result(Outcome.REFUSED, detail="the person is no longer in the room")
        # The transaction id is the journal's id: the homeserver sends once per id.
        path = f"/rooms/{quote(room, safe='')}/send/m.room.message/{effect}"
        try:
            response = await session.call("PUT", path, body=body)
        except ConfigError:
            return result(Outcome.UNKNOWN, detail="no answer")
        if response.status == 429:
            raise _rate_limit(response)
        if response.status == 200 and _json(response).get("event_id"):
            return result(Outcome.DONE, _json(response)["event_id"])
        if 400 <= response.status < 500:
            return result(Outcome.REFUSED, detail=f"status {response.status}")
        return result(Outcome.UNKNOWN, detail=f"status {response.status}")

    async def reconcile(self, ctx, account_id, effect_id):
        """Look for our own event carrying the transaction id. Never sends."""
        session = await self._session(ctx, account_id)
        data = await session.read("/sync", {
            "timeout": "0", "filter": json.dumps({"room": {"timeline": {"limit": 100}}})})
        for joined in ((data.get("rooms") or {}).get("join") or {}).values():
            for event in (joined.get("timeline") or {}).get("events") or ():
                if (event.get("unsigned") or {}).get("transaction_id") == str(effect_id):
                    return EffectResult(
                        outcome=Outcome.DONE, effect_id=effect_id,
                        external_id=event.get("event_id"))
        return EffectResult(
            outcome=Outcome.UNKNOWN, effect_id=effect_id, detail="not in the recent timeline")

    # -- rules ---------------------------------------------------------------

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=_NETWORK, private_messages=True, reply_window=None,
            extras={"intake": INTAKE, "end_to_end_encryption": False},
        )

    async def floors(self, ctx):
        del ctx
        return tuple(NetworkFloor(f.id, f.title, (_SEND,), f.notes) for f in FLOORS)

    async def check(self, ctx, proposed):
        del ctx
        floor = FLOORS[0]
        ok = (getattr(proposed, "action", None) == _SEND
              and getattr(proposed, "answered_kind", None) == _KIND
              and getattr(proposed, "answered_at", None) is not None)
        return (FloorVerdict(floor.id, ok, None if ok else floor.title),)

    # -- what Matrix does not use here ---------------------------------------

    async def verify_webhook(self, headers, body):
        del headers, body
        return False

    async def accept_challenge(self, query):
        del query
        return None

    async def receive(self, headers, body):
        del headers, body
        return ()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        del ctx, account_id, external_id
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        del ctx, permit, account_id, content
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        del ctx, permit, account_id, in_reply_to_external_id, content
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        del ctx, permit, account_id, external_id
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        del ctx, account_id, since
        self._not_wired()
