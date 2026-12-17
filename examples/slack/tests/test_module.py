"""The module's own checks. No socket is opened. Names here are made up."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.errors import NotWired
from kazmax_slack_channel.adapters.channel import SlackChannel
from kazmax_slack_channel.checks import (
    another_post_allowed,
    empty_secret_refused,
    is_vault_reference,
    text_within_limit,
    timestamp_within_window,
    version_shown,
)
from kazmax_slack_channel.http_call import post_json
from kazmax_slack_channel.simulator import SlackChannelSimulator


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
    from kazmax_slack_channel.checks import slack_signature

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
    })
    card = _Card("Approve the reply", "approve the made-up draft")
    sent = asyncio.run(adapter.send_card(object(), object(), "chat", card))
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
