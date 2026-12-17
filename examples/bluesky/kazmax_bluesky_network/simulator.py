"""An in-memory network, and a simulator that listens on 127.0.0.1.

``inject``, ``fetch`` and ``publish`` stay inside the process. ``serve``
listens on 127.0.0.1 for the runtime's ``fetch_new`` and ``reply``. Content
here is made up.
"""

from __future__ import annotations

import json


class BlueskySimulator:
    """Posts and incoming texts for tests. Content here is made up."""

    def __init__(self) -> None:
        self.incoming: list[str] = []
        self.posts: list[str] = []
        self._items: list[dict[str, str]] = []
        self._replies: list[dict[str, str]] = []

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
        self, external_id: str, external_account_id: str, external_user_id: str,
        handle: str, text: str,
    ) -> None:
        """Queue one mention for ``GET /notifications``. Nothing is stored outside."""
        self._items.append({
            "external_id": external_id,
            "external_account_id": external_account_id,
            "external_user_id": external_user_id,
            "handle": handle,
            "text": text,
            "kind": "bluesky.mention",
        })

    async def serve(self):
        """Listen on 127.0.0.1. The caller closes the server."""
        import asyncio

        async def handle(reader, writer) -> None:
            data = await reader.read(65536)
            head, _, raw = data.partition(b"\r\n\r\n")
            line = head.split(b"\r\n", 1)[0].decode()
            parts = line.split(" ")
            path = parts[1] if len(parts) > 1 else "/"
            target = path.split("?", 1)[0]
            if target == "/notifications":
                cursor = ""
                if "?" in path and "cursor=" in path:
                    cursor = path.split("cursor=", 1)[1].split("&", 1)[0]
                pending = [item for item in self._items if not cursor or item["external_id"] > cursor]
                nxt = pending[-1]["external_id"] if pending else cursor
                body = json.dumps({"cursor": nxt, "items": pending}).encode()
            elif target == "/reply" and parts[0] == "POST":
                payload = json.loads(raw.decode() or "{}")
                external = f"reply-{len(self._replies) + 1}"
                self._replies.append({
                    "external_id": external,
                    "text": str(payload.get("text", "")),
                    "in_reply_to": str(payload.get("in_reply_to", "")),
                })
                self.posts.append(str(payload.get("text", "")))
                body = json.dumps({"external_id": external}).encode()
            else:
                body = b'{"items":[]}'
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body))
            writer.write(body)
            await writer.drain()
            writer.close()

        return await asyncio.start_server(handle, "127.0.0.1", 0)


def demo_simulator() -> None:
    """Inject once, fetch once, and publish without leaving the process."""
    sim = BlueskySimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.posts == ["a reply"]


if __name__ == "__main__":
    demo_simulator()
