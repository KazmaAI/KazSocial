"""Outbound HTTP. The only way out is HttpClientPort.request."""

from __future__ import annotations


async def post_json(ctx: object, client: object, url: str, body: bytes) -> object:
    """Send one POST. ``client`` is an HttpClientPort. This function opens no socket.

    A vault reference is never part of the URL or the body.
    """
    from kazsocial.modules.security.ports import OutboundRequest

    if "secret://" in url:
        raise ValueError("a secret is not part of a url")
    if b"secret://" in body:
        raise ValueError("a secret is not part of a body")
    request = OutboundRequest(method="POST", url=url, body=body, timeout_s=10.0)
    return await client.request(ctx, request)  # type: ignore[attr-defined]


def demo_http() -> None:
    """A fake client records the request. Nothing is sent."""
    import asyncio

    from kazsocial.modules.security.ports import OutboundRequest

    class FakeHttp:
        """Stands in for HttpClientPort. It does not open a socket."""

        def __init__(self) -> None:
            self.calls: list[OutboundRequest] = []

        async def request(self, ctx: object, request: OutboundRequest) -> OutboundRequest:
            del ctx
            self.calls.append(request)
            return request

    async def run() -> None:
        client = FakeHttp()
        await post_json(object(), client, "https://127.0.0.1/slack", b"{}")
        assert len(client.calls) == 1
        assert client.calls[0].method == "POST"
        assert client.calls[0].url == "https://127.0.0.1/slack"
        try:
            await post_json(object(), client, "https://127.0.0.1/slack?k=secret://no", b"{}")
        except ValueError as exc:
            assert str(exc) == "a secret is not part of a url"
        else:
            raise AssertionError("a secret was placed in a url")
        assert len(client.calls) == 1

    asyncio.run(run())


if __name__ == "__main__":
    demo_http()
