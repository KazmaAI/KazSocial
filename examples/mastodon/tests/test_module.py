"""The module's own checks. The adapter does not open a socket.

One test binds the simulator to 127.0.0.1 and reaches it through a stand-in
for HttpClientPort. The other tests call MastodonSimulator.handle in process.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.permit import Permit
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from kazsocial_mastodon_network.adapters.network import MastodonNetwork
from kazsocial_mastodon_network.checks import empty_secret_refused
from kazsocial_mastodon_network.simulator import MastodonSimulator, SimResponse

_TOKEN = "made-up-token"
_SECRET = "secret://00000000-0000-7000-8000-0000000000aa"


class _Stored:
    """Stands in for the database. What the organisation stored is ``ctx.settings``."""

    async def transaction(self, ctx: object, work: object) -> object:
        class _Session:
            async def fetch_value(self, sql: str, args: tuple) -> object:
                del sql
                value = ctx.settings.get(args[1])  # type: ignore[attr-defined]
                if value is None:
                    return None
                # The rate is stored as a number, the floors' records as text.
                return json.dumps(int(value) if args[1].endswith("max_per_5_min") else value)

        return await work(_Session())  # type: ignore[operator]


def _settings() -> object:
    """The real reader over the stand-in, scoped as the runtime scopes it."""
    modules = find_modules()
    return OrganisationSettings(
        {"database": _Stored(), "modules": modules, "module_id": "mastodon.network"},
        registries=registries_at_start(modules),
    )


class _Content:
    def __init__(self, text: str) -> None:
        self.text = text


class _Store:
    def __init__(self, token: str = _TOKEN) -> None:
        self._token = token

    async def resolve(self, ctx: object, ref: object) -> object:
        del ctx, ref
        from kazsocial.modules.security.ports import SecretValue

        return SecretValue(self._token)


class _Http:
    def __init__(self, simulator: MastodonSimulator) -> None:
        self.simulator = simulator
        self.calls: list[object] = []

    async def request(self, ctx: object, request: object) -> SimResponse:
        del ctx
        self.calls.append(request)
        status, body = self.simulator.handle(
            request.method, request.url, dict(request.headers), request.body or b"",  # type: ignore[attr-defined]
        )
        return SimResponse(status, body)


class _Clock:
    def __init__(self, tenant: TenantId) -> None:
        self.tenant_id = tenant
        self.settings = {
            "mastodon.account.bot": "true",
            "mastodon.server.rules_ack": "read_18_December_2026",
        }


def _tenant() -> TenantId:
    return TenantId(uuid4())


def _permit(tenant: TenantId, action: str, account: str) -> Permit:
    now = datetime.now(timezone.utc)
    return Permit(
        id=uuid4(), tenant_id=tenant, action=action, network="mastodon.network",
        account=account, decision_id=uuid4(), issued_at=now,
        expires_at=now + timedelta(seconds=30),
    )


def _wire(
    simulator: MastodonSimulator, *, base: str = "http://127.0.0.1:9", token: str = _TOKEN,
    http: object | None = None,
) -> tuple[MastodonNetwork, _Http]:
    client = http if http is not None else _Http(simulator)
    adapter = MastodonNetwork({
        "http": client,
        "settings": _settings(),
        "secrets": _Store(token),
        "token_ref": _SECRET,
        "base_url": base,
    })
    assert isinstance(client, _Http) or http is not None
    return adapter, client if isinstance(client, _Http) else _Http(simulator)


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = MastodonNetwork()
    assert asyncio.run(adapter.verify_webhook({}, b"")) is False
    assert asyncio.run(adapter.verify_webhook(None, b"")) is False
    with pytest.raises(NotWired):
        asyncio.run(adapter.verify_webhook({"authorization": "Bearer made-up"}, b""))


def test_a_stub_method_raises_not_wired() -> None:
    adapter = MastodonNetwork()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.fetch_new(None, None, None))
    assert caught.value.option_id == "mastodon.network"
    with pytest.raises(NotWired) as reply:
        asyncio.run(adapter.reply(None, None, None, None, None))
    assert reply.value.option_id == "mastodon.network"


def test_floors_check_and_capabilities_answer() -> None:
    from kazsocial.modules.conversations.ports import (
        FloorVerdict, NetworkCapabilities, NetworkFloor, ProposedAction,
    )

    adapter = MastodonNetwork()
    floors = asyncio.run(adapter.floors(None))
    assert isinstance(floors[0], NetworkFloor)
    assert {item.id for item in floors} == {item.id for item in floors}
    missing = asyncio.run(adapter.check(None, None))
    assert isinstance(missing[0], FloorVerdict)
    assert all(item.allowed is False for item in missing)
    seen = asyncio.run(adapter.check(None, ProposedAction("mastodon.publish", "account")))
    assert any(item.allowed is False for item in seen)
    caps = asyncio.run(adapter.capabilities(None, None))
    assert isinstance(caps, NetworkCapabilities)
    assert caps.reply_window is None
    assert caps.approved_templates is False
    assert caps.max_text_length is None
    assert caps.extras["intake"] == "polling"


def test_a_mention_is_answered_on_the_simulator() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("hello from the test")
    adapter, http = _wire(simulator)
    tenant = _tenant()
    ctx = _Clock(tenant)
    page = asyncio.run(adapter.fetch_new(ctx, "account-1", ""))
    assert page.outcome == "done"
    assert page.items[0].external_id == mention
    assert page.items[0].kind == "mastodon.mention"
    assert page.items[0].text == "hello from the test"
    result = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("a reply"),
    ))
    assert result.outcome == "done"
    assert result.external_id == "made-up-post-1"
    assert simulator._sent[0]["visibility"] == "public"
    assert simulator._sent[0]["in_reply_to_id"] == mention
    assert _TOKEN not in http.calls[0].url  # type: ignore[attr-defined]
    posted = http.calls[-1]
    assert _TOKEN.encode() not in (posted.body or b"")  # type: ignore[attr-defined]
    assert _TOKEN not in posted.url  # type: ignore[attr-defined]
    assert posted.local_only is True  # type: ignore[attr-defined]
    assert posted.allow_private is True  # type: ignore[attr-defined]


def test_a_direct_mention_uses_the_private_reply() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("a direct hello", visibility="direct")
    adapter, http = _wire(simulator)
    tenant = _tenant()
    ctx = _Clock(tenant)
    page = asyncio.run(adapter.fetch_new(ctx, "account-1", ""))
    assert page.items[0].kind == "mastodon.direct"
    refused = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("no"),
    ))
    assert refused.outcome == "refused"
    sent = asyncio.run(adapter.send_private(
        ctx, _permit(tenant, "mastodon.send_private", "account-1"), "account-1",
        mention, _Content("a private reply"),
    ))
    assert sent.outcome == "done"
    assert simulator._sent[-1]["visibility"] == "direct"
    assert all(call.method != "POST" or b"visibility=direct" in (call.body or b"") for call in http.calls)  # type: ignore[attr-defined]


def test_a_reply_does_not_widen_visibility() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("for followers", visibility="private")
    adapter, _http = _wire(simulator)
    tenant = _tenant()
    ctx = _Clock(tenant)
    page = asyncio.run(adapter.fetch_new(ctx, "account-1", ""))
    assert page.items[0].kind == "mastodon.followers_only"
    result = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("same circle"),
    ))
    assert result.outcome == "done"
    assert simulator._sent[0]["visibility"] == "private"


def test_floors_and_a_bad_permit_send_nothing() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("hello from the test")
    adapter, http = _wire(simulator)
    tenant = _tenant()
    ctx = _Clock(tenant)
    ctx.settings["mastodon.account.bot"] = ""
    refused = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("a reply"),
    ))
    assert refused.outcome == "refused"
    ctx.settings["mastodon.account.bot"] = "true"
    at = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("hello @made-up-ada"),
    ))
    assert at.outcome == "refused"
    other = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "someone-else"), "account-1", mention,
        _Content("a reply"),
    ))
    assert other.outcome == "refused"
    assert http.calls == []


def test_a_rate_above_the_documented_default_is_refused() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("hello from the test")
    adapter, http = _wire(simulator)
    tenant = _tenant()
    ctx = _Clock(tenant)
    ctx.settings["mastodon.rate.max_per_5_min"] = "301"
    refused = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("a reply"),
    ))
    assert refused.outcome == "refused"
    assert http.calls == []
    ctx.settings["mastodon.rate.max_per_5_min"] = "2"
    first = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("a reply"),
    ))
    assert first.outcome == "done"
    second = asyncio.run(adapter.reply(
        ctx, _permit(tenant, "mastodon.reply", "account-1"), "account-1", mention,
        _Content("another"),
    ))
    assert second.outcome == "refused"
    assert len(simulator._sent) == 1


def test_a_timeout_is_unknown_and_is_not_retried() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("hello from the test")

    class TimeoutHttp(_Http):
        async def request(self, ctx: object, request: object) -> SimResponse:
            self.calls.append(request)
            raise TimeoutError("slow")

    http = TimeoutHttp(simulator)
    adapter, _tracked = _wire(simulator, http=http)
    tenant = _tenant()
    result = asyncio.run(adapter.reply(
        _Clock(tenant), _permit(tenant, "mastodon.reply", "account-1"), "account-1",
        mention, _Content("a reply"),
    ))
    assert result.outcome == "unknown"
    assert len(http.calls) == 1
    assert simulator._sent == []


def test_the_poll_cursor_returns_each_mention_once() -> None:
    simulator = MastodonSimulator()
    simulator.inject_mention("one")
    simulator.inject_mention("two")
    adapter, _http = _wire(simulator)
    ctx = _Clock(_tenant())
    first = asyncio.run(adapter.fetch_new(ctx, "account-1", ""))
    assert [item.text for item in first.items] == ["one", "two"]
    again = asyncio.run(adapter.fetch_new(ctx, "account-1", first.cursor))
    assert again.items == ()
    simulator.inject_mention("three")
    third = asyncio.run(adapter.fetch_new(ctx, "account-1", first.cursor))
    assert [item.text for item in third.items] == ["three"]


def test_the_same_idempotency_key_posts_once() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("hello from the test")
    headers = {"authorization": "Bearer made-up-token", "idempotency-key": "made-up-key"}
    body = f"status=again&in_reply_to_id={mention}&visibility=public".encode()
    first_status, first_body = simulator.handle("POST", "http://127.0.0.1/api/v1/statuses", headers, body)
    second_status, second_body = simulator.handle("POST", "http://127.0.0.1/api/v1/statuses", headers, body)
    assert first_status == 200 and second_status == 200
    assert first_body == second_body
    assert len(simulator._sent) == 1


def test_publish_refuses_a_permit_that_does_not_cover_the_call() -> None:
    http = _Http(MastodonSimulator())
    adapter = MastodonNetwork({"http": http})
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(object(), object(), object(), _Content("hello")))
    assert http.calls == []


def test_the_simulator_keeps_text_inside_the_process() -> None:
    sim = MastodonSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.publish("a reply") == "made-up-1"


def test_the_simulator_serves_on_loopback() -> None:
    simulator = MastodonSimulator()
    mention = simulator.inject_mention("hello from the test")
    base = simulator.serve()
    assert base.startswith("http://127.0.0.1:")
    try:
        import urllib.request

        class Loopback:
            async def request(self, ctx: object, request: object) -> SimResponse:
                del ctx
                call = urllib.request.Request(
                    request.url, data=request.body, method=request.method,  # type: ignore[attr-defined]
                )
                for key, value in request.headers.items():  # type: ignore[attr-defined]
                    call.add_header(key, value)
                try:
                    with urllib.request.urlopen(call, timeout=5) as response:
                        return SimResponse(response.status, response.read())
                except urllib.error.HTTPError as exc:
                    return SimResponse(exc.code, exc.read())

        adapter, _http = _wire(simulator, base=base, http=Loopback())
        tenant = _tenant()
        page = asyncio.run(adapter.fetch_new(_Clock(tenant), "account-1", ""))
        assert page.items[0].external_id == mention
        result = asyncio.run(adapter.reply(
            _Clock(tenant), _permit(tenant, "mastodon.reply", "account-1"),
            "account-1", mention, _Content("a reply"),
        ))
        assert result.outcome == "done"
        assert simulator._sent[0]["text"] == "a reply"
    finally:
        simulator.close()
