"""An in-memory Mastodon. It can listen on 127.0.0.1. It stores no real content."""

from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

_VISIBILITY = frozenset({"public", "unlisted", "private", "direct"})


@dataclass(frozen=True, slots=True)
class SimResponse:
    """What a stand-in HttpClientPort returns. This is not a table."""

    status_code: int
    body: bytes


@dataclass(frozen=True, slots=True)
class MastodonIncoming:
    """One made-up mention from a poll. This is not a table."""

    external_id: str
    kind: str
    person_id: str
    text: str
    visibility: str


@dataclass(frozen=True, slots=True)
class MastodonPage:
    """A poll result. This is not a table."""

    items: tuple[MastodonIncoming, ...]
    cursor: str
    outcome: str


@dataclass(frozen=True, slots=True)
class MastodonCall:
    """The outcome of one wired send. This is not a table."""

    outcome: str
    external_id: str = ""
    detail: str = ""


class MastodonSimulator:
    """Posts and incoming texts for tests. Content here is made up.

    ``inject``, ``fetch`` and ``publish`` stay in the process. ``serve``
    listens on 127.0.0.1 only. ``handle`` is the same behaviour without a socket.
    """

    def __init__(self) -> None:
        self.incoming: list[str] = []
        self.posts: list[str] = []
        self._mentions: list[dict[str, str | None]] = []
        self._statuses: dict[str, dict[str, str | None]] = {}
        self._sent: list[dict[str, str]] = []
        self._by_key: dict[str, dict[str, str]] = {}
        self._httpd: ThreadingHTTPServer | None = None
        self.base_url = ""

    def inject(self, text: str) -> None:
        """Queue one made-up incoming text. A later fetch takes it once."""
        self.incoming.append(text)

    def fetch(self) -> tuple[str, ...]:
        """The queued texts, then the queue is empty."""
        found = tuple(self.incoming)
        self.incoming = []
        return found

    def publish(self, text: str) -> str:
        """Record one made-up post and return its id. Nothing is sent."""
        self.posts.append(text)
        return "made-up-1"

    def inject_mention(
        self, text: str, *, visibility: str = "public", person: str = "made-up-ada",
    ) -> str:
        """Queue one made-up mention. Names here are made up."""
        if visibility not in _VISIBILITY:
            raise ValueError("visibility")
        external_id = f"made-up-{len(self._mentions) + 1}"
        row: dict[str, str | None] = {
            "id": external_id,
            "text": text,
            "visibility": visibility,
            "person": person,
            "in_reply_to_id": None,
        }
        self._mentions.append(row)
        self._statuses[external_id] = row
        return external_id

    def serve(self) -> str:
        """Listen on 127.0.0.1 and an ephemeral port. Return the base URL."""
        if self._httpd is not None:
            return self.base_url
        handler = _handler()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        host = server.server_address[0]
        if host != "127.0.0.1":
            server.server_close()
            raise RuntimeError("simulator refused a non-loopback bind")
        server.simulator = self  # type: ignore[attr-defined]
        self._httpd = server
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        self.base_url = f"http://{host}:{port}"
        return self.base_url

    def close(self) -> None:
        """Stop the loopback listener. In-process handle still works."""
        server = self._httpd
        self._httpd = None
        if server is None:
            return
        server.shutdown()
        server.server_close()

    def handle(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes,
    ) -> tuple[int, bytes]:
        """One API call. Nothing leaves this process."""
        parsed = urlparse(url)
        path = parsed.path
        query = parse_qs(parsed.query)
        if _bearer(headers) == "":
            return 401, _dump({"error": "unauthorized"})
        if method == "GET" and path == "/api/v1/notifications":
            return 200, _dump(self._notifications(
                query.get("min_id", [""])[0], query.get("types[]"),
            ))
        if method == "GET" and path.startswith("/api/v1/statuses/"):
            status_id = path.removeprefix("/api/v1/statuses/")
            row = self._statuses.get(status_id)
            if row is None:
                return 404, _dump({"error": "not found"})
            return 200, _dump(_status_json(row))
        if method == "POST" and path == "/api/v1/statuses":
            return self._post(headers, body)
        return 404, _dump({"error": "not found"})

    def _notifications(self, cursor: str, types: list[str] | None = None) -> list[dict[str, object]]:
        if types is not None and "mention" not in types:
            return []
        rows = self._mentions
        if cursor:
            ids = [str(row["id"]) for row in rows]
            if cursor not in ids:
                rows = []
            else:
                rows = rows[ids.index(cursor) + 1:]
        found: list[dict[str, object]] = []
        for row in rows:
            found.append({
                "id": row["id"],
                "type": "mention",
                "account": {"id": row["person"], "acct": row["person"]},
                "status": _status_json(row),
            })
        return found

    def _post(self, headers: Mapping[str, str], body: bytes) -> tuple[int, bytes]:
        key = _header(headers, "idempotency-key")
        if key == "":
            return 400, _dump({"error": "idempotency key required"})
        previous = self._by_key.get(key)
        if previous is not None:
            return 200, _dump(previous)
        form = parse_qs(body.decode("utf-8", errors="replace"))
        text = form.get("status", [""])[0]
        reply_to = form.get("in_reply_to_id", [""])[0]
        visibility = form.get("visibility", [""])[0]
        if not text.strip() or visibility not in _VISIBILITY or not reply_to:
            return 400, _dump({"error": "bad status"})
        if reply_to not in self._statuses:
            return 404, _dump({"error": "not found"})
        external_id = f"made-up-post-{len(self._sent) + 1}"
        stored = {
            "id": external_id,
            "text": text,
            "visibility": visibility,
            "in_reply_to_id": reply_to,
        }
        self._sent.append(stored)
        self._by_key[key] = stored
        self._statuses[external_id] = {
            "id": external_id,
            "text": text,
            "visibility": visibility,
            "person": "made-up-bot",
            "in_reply_to_id": reply_to,
        }
        return 200, _dump(stored)


def _handler() -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        """Loopback only. Does not write the request line."""

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET", b"")

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0") or 0)
            self._dispatch("POST", self.rfile.read(length) if length else b"")

        def _dispatch(self, method: str, body: bytes) -> None:
            simulator = self.server.simulator  # type: ignore[attr-defined]
            headers = {key: value for key, value in self.headers.items()}
            status, payload = simulator.handle(method, self.path, headers, body)
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, fmt: str, *args: object) -> None:
            del fmt, args

    return Handler


def _status_json(row: Mapping[str, str | None]) -> dict[str, str | None]:
    return {
        "id": row["id"],
        "visibility": row["visibility"],
        "text": row["text"],
        "in_reply_to_id": row.get("in_reply_to_id"),
    }


def _dump(payload: object) -> bytes:
    return json.dumps(payload).encode("utf-8")


def _header(headers: Mapping[str, str], name: str) -> str:
    for key, value in headers.items():
        if str(key).lower() == name and isinstance(value, str):
            return value.strip()
    return ""


def _bearer(headers: Mapping[str, str]) -> str:
    value = _header(headers, "authorization")
    prefix = "bearer "
    if value.lower().startswith(prefix):
        return value[len(prefix):].strip()
    return ""


def demo_simulator() -> None:
    """Inject once, fetch once, and publish without leaving the process."""
    sim = MastodonSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.posts == ["a reply"]


if __name__ == "guide_example":
    demo_simulator()
