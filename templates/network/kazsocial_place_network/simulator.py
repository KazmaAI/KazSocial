"""An in-memory network. It never opens a socket and it stores no real content."""

from __future__ import annotations


class PlaceSimulator:
    """Posts and incoming texts for tests. Content here is made up."""

    def __init__(self) -> None:
        self.incoming: list[str] = []
        self.posts: list[str] = []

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


def demo_simulator() -> None:
    """Inject once, fetch once, and publish without leaving the process."""
    sim = PlaceSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.posts == ["a reply"]


if __name__ == "guide_example":
    demo_simulator()


class PlaceAnswers:
    """An HTTP client with its own answer for each request, for ``for_check`` and tests.

    ``answers`` maps (method, path) to a JSON body. A request with no answer
    gets 404. It opens no socket.
    """

    def __init__(self, answers: dict[tuple[str, str], object]) -> None:
        self.answers = answers

    async def request(self, ctx: object, request: object) -> object:
        import json
        from urllib.parse import urlsplit

        from kazsocial.modules.security.ports import OutboundResponse

        del ctx
        asked = (request.method, urlsplit(request.url).path)  # type: ignore[attr-defined]
        found = self.answers.get(asked)
        return OutboundResponse(
            status=404 if found is None else 200, headers={},
            body=json.dumps(found).encode("utf-8"),
        )


def demo_answers_by_request() -> None:
    """A read and a send get different answers."""
    import asyncio

    from kazsocial.modules.security.ports import OutboundRequest

    client = PlaceAnswers({
        ("GET", "/rooms/r1/members"): {"member": True},
        ("PUT", "/rooms/r1/send"): {"id": "made-up-1"},
    })

    async def run() -> None:
        read = await client.request(None, OutboundRequest(
            method="GET", url="https://example.invalid/rooms/r1/members"))
        sent = await client.request(None, OutboundRequest(
            method="PUT", url="https://example.invalid/rooms/r1/send", body=b"{}"))
        missing = await client.request(None, OutboundRequest(
            method="GET", url="https://example.invalid/other"))
        assert read.body == b'{"member": true}'
        assert sent.body == b'{"id": "made-up-1"}'
        assert missing.status == 404

    asyncio.run(run())


if __name__ == "guide_example":
    demo_answers_by_request()
