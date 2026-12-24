"""The module's own checks. No socket is opened. Names here are made up."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from kazsocial_slack_channel.adapters.channel import SlackChannel
from kazsocial_slack_channel.checks import (
    another_post_allowed,
    empty_secret_refused,
    is_vault_reference,
    text_within_limit,
    timestamp_within_window,
    version_shown,
)
from kazsocial_slack_channel.http_call import post_json
from kazsocial_slack_channel.simulator import SlackChannelSimulator


class _FakeHttp:
    def __init__(self) -> None:
        self.calls: list[object] = []

    async def request(self, ctx: object, request: object) -> object:
        del ctx
        self.calls.append(request)
        return _Response(b'{"ok":true,"ts":"1"}')


class _Message:
    def __init__(self, text: str) -> None:
        self.text = text


class _Card:
    def __init__(self, title: str, body: str) -> None:
        self.title = title
        self.body = body
        self.buttons = ()


class _Response:
    def __init__(self, body: bytes) -> None:
        self.status = 200
        self.body = body


class _Stored:
    """Stands in for the database: one organisation's stored settings."""

    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx
        values = self.values

        class _Session:
            async def fetch_value(self, sql: str, args: tuple) -> object:
                del sql
                return json.dumps(values[args[1]]) if args[1] in values else None

        return await work(_Session())  # type: ignore[operator]


def _settings(values: dict[str, object] | None = None) -> object:
    """The real reader over a stand-in database, as the runtime would scope it."""
    modules = find_modules()
    return OrganisationSettings(
        {"database": _Stored({} if values is None else values), "modules": modules, "module_id": "slack.channel"},
        registries=registries_at_start(modules),
    )


_ORGANISATION = SimpleNamespace(tenant_id=uuid4())


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    adapter = SlackChannel()
    refused = asyncio.run(adapter.verify_webhook({}, b"", "  "))
    assert refused is False


def test_a_missing_header_is_not_an_empty_secret() -> None:
    """A missing header is false. It is not treated as a proved signature."""
    adapter = SlackChannel()
    assert asyncio.run(adapter.verify_webhook({}, b"", "not-a-real-secret")) is False


def test_a_blank_signature_is_refused() -> None:
    adapter = SlackChannel({"now": 1000})
    headers = {"X-Slack-Signature": "  ", "X-Slack-Request-Timestamp": "1000"}
    refused = asyncio.run(adapter.verify_webhook(headers, b"{}", "not-a-real-secret"))
    assert refused is False


def test_a_current_signature_is_accepted() -> None:
    from kazsocial_slack_channel.checks import slack_signature

    secret = "not-a-real-secret"
    body = b'{"type":"message"}'
    signature = slack_signature(secret, "1000", body)
    adapter = SlackChannel({"now": 1000})
    headers = {"X-Slack-Signature": signature, "X-Slack-Request-Timestamp": "1000"}
    assert asyncio.run(adapter.verify_webhook(headers, body, secret)) is True
    old = SlackChannel({"now": 1000 + 301})
    assert asyncio.run(old.verify_webhook(headers, body, secret)) is False


def test_a_present_signature_is_not_accepted() -> None:
    adapter = SlackChannel({"now": 1000})
    headers = {"x-slack-signature": "v0=made-up", "x-slack-request-timestamp": "1000"}
    assert asyncio.run(adapter.verify_webhook(headers, b"{}", "not-a-real-secret")) is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = SlackChannel()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.health(None, None))
    assert caught.value.option_id == "slack.channel"


def test_an_empty_webhook_never_returns_true() -> None:
    adapter = SlackChannel()
    assert asyncio.run(adapter.verify_webhook({}, b"", "")) is False
    assert asyncio.run(adapter.verify_webhook({}, b"", "   ")) is False


def test_an_empty_handshake_is_not_a_challenge() -> None:
    adapter = SlackChannel()
    assert asyncio.run(adapter.handshake({}, {}, b"")) is None
    body = b'{"type":"url_verification","challenge":"made-up"}'
    reply = asyncio.run(adapter.handshake({}, {}, body))
    assert reply is not None
    assert reply.status == 200
    assert reply.body == b"made-up"


def test_send_message_raises_before_any_request() -> None:
    """A stub send raises NotWired and records no request."""
    fake = _FakeHttp()
    adapter = SlackChannel({"http": fake, "base_url": "http://127.0.0.1"})
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_message(object(), object(), "chat", _Message("hello from the desk")))
    assert fake.calls == []


def test_a_long_message_is_not_sent() -> None:
    fake = _FakeHttp()
    adapter = SlackChannel({"http": fake})
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_message(object(), object(), "chat", _Message("x" * 4001)))
    assert fake.calls == []
    assert text_within_limit("x" * 4001) is False


def test_send_card_posts_to_the_simulator() -> None:
    fake = _FakeHttp()
    adapter = SlackChannel({
        "http": fake, "base_url": "http://127.0.0.1:9", "allow_private": True,
        "settings": _settings(),
    })
    card = _Card("Approve the reply", "approve the made-up draft")
    sent = asyncio.run(adapter.send_card(_ORGANISATION, object(), "chat", card))
    assert sent.external_id == "1"
    assert len(fake.calls) == 1
    assert getattr(fake.calls[0], "url") == "http://127.0.0.1:9/card"
    assert b"approve the made-up draft" in getattr(fake.calls[0], "body")


def test_an_unbound_card_is_not_sent() -> None:
    fake = _FakeHttp()
    adapter = SlackChannel({"http": fake, "base_url": "http://127.0.0.1:9"})
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_card(object(), object(), "chat", _Card("", "")))
    assert fake.calls == []


def test_a_secret_is_not_part_of_a_url() -> None:
    fake = _FakeHttp()
    with pytest.raises(ValueError, match="a secret is not part of a url"):
        asyncio.run(post_json(object(), fake, "https://127.0.0.1/slack?k=secret://no", b"{}"))
    assert fake.calls == []


def test_a_link_code_works_once() -> None:
    sim = SlackChannelSimulator()
    sim.send_card("approve", "draft-1", "v1")
    code = sim.issue_code("member-1")
    assert code != "one-time"
    with pytest.raises(ValueError, match="code already outstanding"):
        sim.issue_code("member-2")
    assert sim.redeem(code) == "member-1"
    with pytest.raises(ValueError, match="unknown code"):
        sim.redeem(code)


def test_a_card_matches_only_the_version_shown() -> None:
    sim = SlackChannelSimulator()
    sim.send_card("approve the made-up draft", "draft-1", "v1")
    assert sim.shown("draft-1", "v1") == "shown"
    assert sim.shown("draft-1", "v1") == "shown"
    with pytest.raises(ValueError, match="version was not shown"):
        sim.shown("draft-1", "v2")
    with pytest.raises(ValueError, match="unbound card"):
        sim.send_card("approve", "draft-1", "")
    assert version_shown("v1", "v2") is False


def test_replay_rate_and_vault_rules() -> None:
    assert timestamp_within_window("1000", 1000) is True
    assert timestamp_within_window("1000", 1301) is False
    assert another_post_allowed(0) is True
    assert another_post_allowed(1) is False
    assert is_vault_reference("secret://slack/signing") is True
    assert is_vault_reference("not-a-real-secret") is False
    assert is_vault_reference("") is False


class _CardDb:
    """The two rows the desk's decision reads, and the one update it may write."""

    def __init__(self) -> None:
        self.status = "pending"
        self.updates: list[str] = []

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx
        return await work(_CardSession(self))  # type: ignore[operator]


class _CardSession:
    def __init__(self, db: _CardDb) -> None:
        self.db = db

    async def fetch_one(self, sql: str, args: object) -> object:
        del args
        if "from channel_links" in sql:
            return {"id": "link-1", "member_id": "member-1"}
        if "from channel_approval_cards" in sql:
            return {
                "link_id": "link-1", "member_id": "member-1", "status": self.db.status,
                "expires_at": None, "channel": "slack.channel",
                "approval_request_id": "request-1",
            }
        return None

    async def fetch_value(self, sql: str, args: object) -> object:
        """Nothing bars this member from deciding."""
        del sql, args
        return None

    async def execute(self, sql: str, args: object) -> None:
        self.db.updates.append(sql)
        if sql.startswith("update channel_approval_cards set status = %s"):
            self.db.status = args[0]  # type: ignore[index]


def test_a_replayed_signed_request_changes_nothing() -> None:
    """The signature verifies a replay; the desk decides one card once."""
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId
    from kazsocial.modules.channels.ports import ChannelConnection
    from kazsocial.modules.channels.services.desk import ApprovalDesk
    from kazsocial_slack_channel.checks import slack_signature
    import uuid

    secret = "not-a-real-secret"
    body = b'{"type":"button","value":"approve:card-1","user":"U1","channel":"C1","ts":"1"}'
    headers = {
        "X-Slack-Signature": slack_signature(secret, "1000", body),
        "X-Slack-Request-Timestamp": "1000",
    }
    adapter = SlackChannel({"now": 1000})
    assert asyncio.run(adapter.verify_webhook(headers, body, secret)) is True
    assert asyncio.run(adapter.verify_webhook(headers, body, secret)) is True
    first = asyncio.run(adapter.parse_webhook(headers, body))
    second = asyncio.run(adapter.parse_webhook(headers, body))
    read = lambda found: [(m.kind, m.sender_id, m.external_id, m.button_payload) for m in found]
    assert read(first) == read(second) and len(first) == 1
    assert first[0].button_payload == "approve:card-1"

    db = _CardDb()
    desk = ApprovalDesk(db, adapter, None, None)  # type: ignore[arg-type]
    connection = ChannelConnection(
        id=uuid.uuid4(), kind="slack.channel", name="desk", adapter="slack.channel",
    )
    ctx = Context(
        tenant_id=TenantId(uuid.uuid4()), actor=Actor(ActorKind.SYSTEM, uuid.uuid4()),
        trace_id="replay",
    )
    asyncio.run(desk._decide(ctx, connection, "U1", "approve", "card-1"))
    asyncio.run(desk._decide(ctx, connection, "U1", "approve", "card-1"))
    assert db.status == "accepted"
    assert len(db.updates) == 1
