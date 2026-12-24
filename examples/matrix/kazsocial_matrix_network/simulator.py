"""In-memory homeservers behind ``HttpClientPort.request``. No socket, made-up content."""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qs, unquote, urlsplit

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.security.ports import OutboundResponse


class Homeserver:
    """One server: an append-only log of events; a sync token is a log position."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.tokens: dict[str, str] = {}  # access token -> user id
        self.log: list[tuple[str, str, dict]] = []  # (kind, room, payload)
        self.rooms: dict[str, dict] = {}
        self.txns: dict[tuple[str, str], str] = {}
        self.syncs = 0
        self.sends: list[dict] = []
        self.generation = 1
        #: faults, each used once: "sync_429", "send_429", "lose_send"
        self.faults: list[str] = []
        self._n = 0
        self._clock = 0

    def _id(self, mark: str) -> str:
        self._n += 1
        return f"{mark}{self.name}-{self._n}"

    def account(self, user: str, token: str) -> None:
        self.tokens[token] = user

    def _event(self, room: str, kind: str, sender: str, content: dict, **more) -> str:
        self._clock = max(self._clock + 1, int(time.time() * 1000))
        event = {"type": kind, "sender": sender, "content": content, "event_id": self._id("$"),
                 "origin_server_ts": self._clock, **more}
        self.log.append(("event", room, event))
        return event["event_id"]

    # -- what a person does ----------------------------------------------------

    def open_direct(self, person: str, account: str, *, encrypted: bool = False) -> str:
        room = self._id("!")
        self.rooms[room] = {"members": {person}, "invited": {account}, "encrypted": encrypted}
        self.log.append(("invite", room, {"to": account, "from": person}))
        return room

    def join_now(self, room: str, user: str) -> None:
        self.rooms[room]["invited"].discard(user)
        self.rooms[room]["members"].add(user)

    def say(self, room: str, person: str, text: str, msgtype: str = "m.text") -> str:
        if self.rooms[room]["encrypted"]:
            return self._event(room, "m.room.encrypted", person, {"ciphertext": "made-up"})
        return self._event(room, "m.room.message", person, {"msgtype": msgtype, "body": text})

    def edit(self, room: str, person: str, original: str, text: str) -> str:
        return self._event(room, "m.room.message", person, {
            "msgtype": "m.text", "body": "* " + text,
            "m.new_content": {"msgtype": "m.text", "body": text},
            "m.relates_to": {"rel_type": "m.replace", "event_id": original}})

    def redact(self, room: str, person: str, original: str, *, old: bool = False) -> None:
        for _kind, _room, event in self.log:
            if event.get("event_id") == original:
                event["content"] = {}
        if old:
            self._event(room, "m.room.redaction", person, {}, redacts=original)
        else:
            self._event(room, "m.room.redaction", person, {"redacts": original})

    def leave(self, room: str, person: str) -> None:
        self.rooms[room]["members"].discard(person)
        self._event(room, "m.room.member", person, {"membership": "leave"}, state_key=person)

    def forget_tokens(self) -> None:
        """Every sync token given so far is now refused."""
        self.generation += 1

    # -- the API ----------------------------------------------------------------

    def handle(self, user: str, method: str, path: str, query: dict, body: dict):
        parts = [unquote(p) for p in path.split("/")[4:]]  # after /_matrix/client/v3
        if parts == ["sync"]:
            return self._sync(user, query)
        if parts[0] == "join" and method == "POST":
            self.join_now(parts[1], user)
            return 200, {"room_id": parts[1]}, {}
        room = self.rooms.get(parts[1])
        if room is None or user not in room["members"]:
            return 403, {"errcode": "M_FORBIDDEN"}, {}
        if parts[2] == "joined_members":
            return 200, {"joined": {m: {"display_name": "Made Up"} for m in room["members"]}}, {}
        if parts[2] == "state":
            if room["encrypted"]:
                return 200, {"algorithm": "m.megolm.v1.aes-sha2"}, {}
            return 404, {"errcode": "M_NOT_FOUND"}, {}
        if parts[2] == "messages":
            end = int(query["from"].split("_")[1])
            start = int(query.get("to", "s0_0").split("_")[1])
            found = [e for k, r, e in self.log[start:end] if k == "event" and r == parts[1]]
            return 200, {"chunk": found[::-1]}, {}
        if parts[2] == "send" and method == "PUT":
            txn = (user, parts[4])
            if "send_429" in self.faults:
                self.faults.remove("send_429")
                return 429, {"errcode": "M_LIMIT_EXCEEDED"}, {"retry-after": "5"}
            if txn not in self.txns:
                self.txns[txn] = self._event(
                    parts[1], parts[3], user, body, unsigned={"transaction_id": parts[4]})
                self.sends.append({"room": parts[1], "from": user, "txn": parts[4], **body})
            if "lose_send" in self.faults:
                self.faults.remove("lose_send")
                raise ConfigError("Timed out. انتهت المهلة.")
            return 200, {"event_id": self.txns[txn]}, {}
        return 404, {"errcode": "M_UNRECOGNIZED"}, {}

    def _sync(self, user: str, query: dict):
        self.syncs += 1
        if "sync_429" in self.faults:
            self.faults.remove("sync_429")
            return 429, {"errcode": "M_LIMIT_EXCEEDED", "retry_after_ms": 5000}, {}
        since = query.get("since")
        start = 0
        if since:
            generation, _, position = since.partition("_")
            if generation != f"s{self.generation}":
                return 400, {"errcode": "M_UNKNOWN", "error": "Invalid stream token"}, {}
            start = int(position)
        limit = json.loads(query.get("filter", "{}"))["room"]["timeline"]["limit"]
        rooms: dict = {"invite": {}, "join": {}}
        for room, state in self.rooms.items():
            if user in state["invited"]:
                inviter = next(iter(state["members"]), "")
                events = [{"type": "m.room.member", "state_key": user, "sender": inviter,
                           "content": {"membership": "invite", "is_direct": True}}]
                if state["encrypted"]:
                    events.append({"type": "m.room.encryption", "state_key": "", "content": {}})
                rooms["invite"][room] = {"invite_state": {"events": events}}
            elif user in state["members"]:
                new = [(i, e) for i, (k, r, e) in enumerate(self.log)
                       if i >= start and k == "event" and r == room]
                if not new:
                    continue
                shown = new[-limit:]
                rooms["join"][room] = {"timeline": {
                    "events": [e for _i, e in shown], "limited": len(new) > limit,
                    "prev_batch": f"s{self.generation}_{shown[0][0]}"}}
        return 200, {"next_batch": f"s{self.generation}_{len(self.log)}", "rooms": rooms}, {}


class MatrixSimulator:
    """Several homeservers, chosen by the host of the request's URL."""

    def __init__(self) -> None:
        self.servers: dict[str, Homeserver] = {}
        self.calls: list[str] = []

    def server(self, host: str) -> Homeserver:
        return self.servers.setdefault(host, Homeserver(host))

    async def request(self, ctx: object, request) -> OutboundResponse:
        del ctx
        url = urlsplit(request.url)
        self.calls.append(f"{request.method} {url.netloc}{url.path}")
        server = self.servers[url.netloc]
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token not in server.tokens:
            status, body, headers = 401, {"errcode": "M_UNKNOWN_TOKEN"}, {}
        else:
            status, body, headers = server.handle(
                server.tokens[token], request.method, url.path,
                {k: v[0] for k, v in parse_qs(url.query).items()},
                json.loads(request.body) if request.body else {})
        return OutboundResponse(status=status, headers=headers, body=json.dumps(body).encode())
