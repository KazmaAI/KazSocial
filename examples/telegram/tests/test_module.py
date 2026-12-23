"""The module's own checks. No socket is opened and all content is made up."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazmax.kernel.effects import Outcome
from kazmax.kernel.errors import NotWired, RefusedBeforeEffect
from kazmax.modules.conversations.ports import ProposedAction, is_opt_out, webhook_secret
from kazmax_telegram_network.adapters.network import TelegramNetwork, new_webhook_secret
from kazmax_telegram_network.simulator import TelegramSimulator

HEADER = "x-telegram-bot-api-secret-token"


def headers(bot: str = "700001") -> dict[str, str]:
    return {HEADER: f"{bot}_made-up"}


def received(body: bytes, bot: str = "700001"):
    return asyncio.run(TelegramNetwork().receive(headers(bot), body))


def test_the_secret_header_must_equal_the_accounts_secret() -> None:
    adapter = TelegramNetwork({"secret": "700001_made-up"})
    assert webhook_secret(adapter.config) == "700001_made-up"
    assert asyncio.run(adapter.verify_webhook(headers(), b"{}")) is True
    assert asyncio.run(adapter.verify_webhook(headers("700002"), b"{}")) is False
    assert asyncio.run(adapter.verify_webhook({}, b"{}")) is False
    assert asyncio.run(TelegramNetwork({"secret": " "}).verify_webhook({HEADER: " "}, b"{}")) is False


def test_a_new_secret_fits_setwebhook() -> None:
    secret = new_webhook_secret("700001")
    assert secret.startswith("700001_") and len(secret) <= 256
    assert all(c.isascii() and (c.isalnum() or c in "_-") for c in secret)


def test_a_private_text_names_the_bot_from_the_header() -> None:
    (item,) = received(TelegramSimulator().message(555, 7, "hello"), "700002")
    assert item.external_account_id == "700002"
    assert (item.external_id, item.conversation_external_id) == ("555:7", "555")
    assert item.edited_at is None


def test_an_edit_keeps_the_id_and_says_when() -> None:
    (item,) = received(TelegramSimulator().message(555, 7, "new", edit_date=1700000100))
    assert item.external_id == "555:7" and item.text == "new"
    assert item.edited_at == datetime.fromtimestamp(1700000100, timezone.utc)


def test_a_block_and_an_unblock_are_events() -> None:
    sim = TelegramSimulator()
    assert received(sim.membership(555, "kicked", date=1700000000))[0].kind == "telegram.block"
    assert received(sim.membership(555, "member", date=1700000001))[0].kind == "telegram.unblock"


@pytest.mark.parametrize("body", [
    b"", b"[]", b"\xff", b"{" * 5000, b'{"message": 1}',
    b'{"message": {"chat": {"id": -1, "type": "group"}, "from": {"id": 1, "is_bot": false},'
    b' "message_id": 1, "date": 1, "text": "x"}}',
])
def test_anything_else_is_nothing(body: bytes) -> None:
    assert received(body) == ()


def verdicts(**facts) -> list[bool]:
    proposed = SimpleNamespace(action="conversations.send_private", **facts)
    return [v.allowed for v in asyncio.run(TelegramNetwork().check(None, proposed))]


def test_the_floors_need_known_facts() -> None:
    now = datetime.now(timezone.utc)
    assert verdicts(answered_kind="telegram.message", answered_at=now, person_blocked=False) == [True, True]
    assert verdicts() == [False, False]
    assert verdicts(answered_kind="telegram.message", answered_at=now, person_blocked=True) == [True, False]
    bare = asyncio.run(TelegramNetwork().check(None, ProposedAction("conversations.send_private", "a")))
    assert not any(v.allowed for v in bare)


class Permit:
    """Not a real permit: the adapter must refuse it."""


def test_a_send_without_a_permit_leaves_nothing() -> None:
    sim = TelegramSimulator()
    adapter = TelegramNetwork({"http": sim})
    content = SimpleNamespace(text="hi", extras={"effect_id": uuid4()})
    result = asyncio.run(adapter.send_private(
        SimpleNamespace(tenant_id=uuid4()), Permit(), uuid4(), "555", content))
    assert result.outcome is Outcome.REFUSED and sim.attempts == 0


def answered(failure: str):
    sim = TelegramSimulator()
    sim.fail_next = failure
    request = SimpleNamespace(
        body=b'{"chat_id": "555", "text": "hi"}', url="https://x.test/botT/sendMessage")
    response = asyncio.run(sim.request(None, request))
    return TelegramNetwork._answered(response, uuid4(), "555")


def test_a_rate_limit_says_when_to_try_again() -> None:
    before = datetime.now(timezone.utc)
    with pytest.raises(RefusedBeforeEffect) as caught:
        answered("rate_limit")
    assert caught.value.reason == "rate_limited"
    assert caught.value.not_before >= before + timedelta(seconds=5)


def test_answers() -> None:
    assert answered("").external_id == "555:1001"
    assert answered("blocked").outcome is Outcome.REFUSED
    response = SimpleNamespace(status=502, body=b"<html>")
    assert TelegramNetwork._answered(response, uuid4(), "555").outcome is Outcome.UNKNOWN


def test_reconcile_cannot_tell_and_public_calls_are_not_wired() -> None:
    assert asyncio.run(TelegramNetwork().reconcile(None, None, uuid4())).outcome is Outcome.UNKNOWN
    with pytest.raises(NotWired):
        asyncio.run(TelegramNetwork().publish(None, None, None, None))


def test_the_built_in_opt_out_words() -> None:
    assert is_opt_out("stop") and is_opt_out("إيقاف")
    assert not is_opt_out("/stop")  # Telegram's usual command form is not one
    assert is_opt_out("/stop", ("/stop",))
