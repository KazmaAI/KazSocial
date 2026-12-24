"""Outbound HTTP. The only way out is HttpClientPort.request."""

from __future__ import annotations


async def post_json(
    ctx: object, client: object, url: str, body: bytes, headers: dict[str, str] | None = None,
    *, method: str = "POST",
) -> object:
    """Send one request, a POST unless *method* says otherwise. ``client`` is an HttpClientPort. This function opens no socket."""
    from kazsocial.modules.security.ports import OutboundRequest

    # allow_private: the sample URL is loopback. Other fields keep the port defaults.
    request = OutboundRequest(
        method=method, url=url, headers=dict(headers or {}), body=body, allow_private=True,
    )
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
        await post_json(object(), client, "https://127.0.0.1/", b"{}")
        assert len(client.calls) == 1
        assert client.calls[0].method == "POST"
        assert client.calls[0].url == "https://127.0.0.1/"
        assert client.calls[0].allow_private is True

    asyncio.run(run())


if __name__ == "guide_example":
    demo_http()
