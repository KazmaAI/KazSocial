"""The module's own checks. No socket is opened. Content here is made up."""

from __future__ import annotations

import asyncio
import tomllib
from pathlib import Path

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial_bluesky_network.adapters.network import BlueskyNetwork
from kazsocial_bluesky_network.checks import empty_secret_refused
from kazsocial_bluesky_network.kinds import FLOORS, HELD, INTAKE
from kazsocial_bluesky_network.settings import SETTINGS
from kazsocial_bluesky_network.simulator import BlueskySimulator

_ROOT = Path(__file__).resolve().parents[1]
_PACKAGE = _ROOT / "kazsocial_bluesky_network"
_REVIEWED = {
    "guidelines_ok": True,
    "copyright_ok": True,
    "report_path": True,
}


def _allowed(verdicts, floor_id: str) -> bool:
    return next(item.allowed for item in verdicts if item.id == floor_id)


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = BlueskyNetwork()
    assert asyncio.run(adapter.verify_webhook({}, b"")) is False
    assert asyncio.run(adapter.verify_webhook({"x-example-secret": "  "}, b"")) is False
    assert asyncio.run(adapter.verify_webhook({"x-example-secret": "present"}, b"")) is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = BlueskyNetwork()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.fetch_new(None, None, None))
    assert caught.value.option_id == "bluesky.network"


def test_a_missing_feature_answers_closed() -> None:
    """No webhook and no handshake. The closed answers are false, none and ()."""
    adapter = BlueskyNetwork()
    assert asyncio.run(adapter.accept_challenge({})) is None
    assert asyncio.run(adapter.accept_challenge({"challenge": "made-up"})) is None
    assert asyncio.run(adapter.receive({}, b"")) == ()
    assert asyncio.run(adapter.receive({"x-example-secret": "present"}, b"{}")) == ()


def test_floors_check_and_capabilities_answer() -> None:
    from kazsocial.modules.conversations.ports import NetworkCapabilities, NetworkFloor

    adapter = BlueskyNetwork()
    floors = asyncio.run(adapter.floors(None))
    assert floors and all(isinstance(item, NetworkFloor) for item in floors)
    assert {item.id for item in floors} == {item.id for item in FLOORS}
    checked = asyncio.run(adapter.check(None, None))
    assert {item.floor_id for item in checked} == {item.id for item in FLOORS}
    assert all(item.allowed is False for item in checked)
    caps = asyncio.run(adapter.capabilities(None, None))
    assert isinstance(caps, NetworkCapabilities)
    assert caps.reply_window is None
    assert caps.extras["intake"] == INTAKE


def test_a_port_proposal_is_refused_when_the_text_is_bulk() -> None:
    from kazsocial.modules.conversations.ports import ProposedAction

    adapter = BlueskyNetwork()
    allowed = asyncio.run(adapter.check(None, ProposedAction(
        action="conversations.reply", account_id=None, interaction_id="made-up", text="hello",
    )))
    assert all(item.allowed for item in allowed)
    refused = asyncio.run(adapter.check(None, ProposedAction(
        action="conversations.reply", account_id=None, interaction_id="made-up", text="bulk reply",
    )))
    assert any(item.floor_id == "bluesky.floor.no_spam" and item.allowed is False for item in refused)


def test_spam_and_size_floors_refuse() -> None:
    from kazsocial_bluesky_network.checks import proposal_verdicts

    like = proposal_verdicts({"action": "bluesky.like"})
    assert _allowed(like, "bluesky.floor.no_spam") is False
    clicked = proposal_verdicts({
        "action": "bluesky.like",
        "person_initiated": True,
    })
    assert _allowed(clicked, "bluesky.floor.no_spam") is True
    huge = proposal_verdicts({
        "action": "bluesky.publish",
        "image_bytes": 1_000_001,
        **_REVIEWED,
    })
    assert _allowed(huge, "bluesky.floor.stated_maxima") is False
    private = proposal_verdicts({
        "action": "bluesky.send_private",
        "person_initiated": True,
        **_REVIEWED,
    })
    assert _allowed(private, "bluesky.floor.private_consent") is False


def test_publish_raises_before_any_request() -> None:
    """A stub publish raises NotWired and records no request."""

    class Fake:
        def __init__(self) -> None:
            self.calls: list[object] = []

        async def request(self, ctx: object, request: object) -> object:
            del ctx
            self.calls.append(request)
            return request

    class Content:
        text = "hello from a made-up test"

    fake = Fake()
    adapter = BlueskyNetwork({"http": fake, "base_url": "http://127.0.0.1"})
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(object(), object(), object(), Content()))
    assert fake.calls == []


def test_covers_uses_permit_allows() -> None:
    """The reply permit check is Permit.allows: tenant, action, network, account, expiry."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from uuid import uuid4

    from kazsocial.kernel.ids import TenantId
    from kazsocial.kernel.permit import Permit
    from kazsocial_bluesky_network.adapters.network import _covers

    tenant = TenantId(uuid4())
    now = datetime.now(timezone.utc)
    ctx = SimpleNamespace(tenant_id=tenant)

    def permit(**changed: object) -> Permit:
        fields: dict[str, object] = {
            "id": uuid4(), "tenant_id": tenant, "action": "conversations.reply",
            "network": "bluesky.network", "account": "acct", "decision_id": uuid4(),
            "issued_at": now, "expires_at": now + timedelta(seconds=20),
        }
        fields.update(changed)
        return Permit(**fields)  # type: ignore[arg-type]

    assert _covers(ctx, permit(), "acct") is True
    assert _covers(ctx, permit(tenant_id=TenantId(uuid4())), "acct") is False
    assert _covers(ctx, permit(action="conversations.publish"), "acct") is False
    assert _covers(ctx, permit(network="other.network"), "acct") is False
    assert _covers(ctx, permit(), "other") is False
    old = now - timedelta(seconds=40)
    assert _covers(ctx, permit(issued_at=old, expires_at=old + timedelta(seconds=20)), "acct") is False
    assert _covers(ctx, None, "acct") is False


def test_the_simulator_keeps_text_inside_the_process() -> None:
    sim = BlueskySimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.posts == ["a reply"]


def test_intake_is_polling_and_the_private_kind_is_new() -> None:
    assert INTAKE == "polling"
    sql = (_PACKAGE / "migrations" / "0001_notes.sql").read_text(encoding="utf-8")
    assert "update of kind, lifted_at" in sql
    assert "00000000-0000-7000-8000-00000000f101" not in sql
    assert "bluesky.direct_message" in sql
    assert "tenant_id uuid not null" in sql
    assert "force row level security" in sql
    assert "kazsocial.tenant_id" in sql


def test_the_profile_cannot_raise_a_maximum_or_turn_a_floor_off() -> None:
    profile = tomllib.loads(
        (_PACKAGE / "profiles" / "bluesky.profile.toml").read_text(encoding="utf-8")
    )
    on = set(profile["options_on"])
    assert on.isdisjoint({item.id for item in FLOORS})
    assert on.isdisjoint({item.id for item in HELD})
    assert "bluesky.held.app_password" not in on
    for setting in SETTINGS:
        assert profile["settings"][setting.id] <= setting.maximum
        assert "reply.max_chars" not in setting.id
