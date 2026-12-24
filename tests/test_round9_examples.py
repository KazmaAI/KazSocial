"""Round nine: what the review found in the shipped examples. Findings 1 and 6."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import pytest

import test_round7_desk as desk
from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind
from kazsocial.modules.security.adapters.http import _arm_logs
from kazsocial.modules.security.ports import OutboundRequest, redact_secrets

_TOKEN = "aW50ZXJhY3Rpb246MTIzNDU2Nzg5MDpNYWRlVXA"  # made up
_CALLBACK = f"https://discord.example/api/v10/interactions/41771983423143937/{_TOKEN}/callback"


def test_a_discord_interaction_token_is_in_no_log_and_no_repr(caplog) -> None:
    log = _arm_logs()
    with caplog.at_level(logging.INFO):
        log.info("http %s %s", "POST", _CALLBACK)
        logging.getLogger("httpx").info("HTTP Request: %s %s", "POST", _CALLBACK)
    lines = [record.getMessage() for record in caplog.records
             if record.name in ("kazsocial.http", "httpx")]
    assert len(lines) == 2
    for line in (*lines, repr(OutboundRequest("POST", _CALLBACK)),
                 redact_secrets(_CALLBACK.split("discord.example", 1)[1])):
        assert _TOKEN not in line and "/callback" in line, line


def test_an_apostrophe_in_a_path_hides_no_token() -> None:
    url = f"https://example.org/o'hare/{_TOKEN}/callback?key=made-up-key"
    request = repr(OutboundRequest("POST", url))
    assert _TOKEN not in request and "made-up-key" not in request
    assert _TOKEN not in redact_secrets(f"/o'hare/{_TOKEN}/callback")


def test_the_librarys_own_details_are_not_logged(caplog) -> None:
    """httpcore prints whole response headers, a relative redirect among them."""
    _arm_logs()
    library = logging.getLogger("httpcore.http11")
    with caplog.at_level(logging.DEBUG, logger="httpcore.http11"):
        library.debug("receive_response_headers.complete return_value=%r",
                      [(b"Location", f"/next/{_TOKEN}".encode())])
        library.warning("a warning is kept")
    assert [record.getMessage() for record in caplog.records
            if record.name == "httpcore.http11"] == ["a warning is kept"]


def test_a_button_press_does_not_show_what_answers_it() -> None:
    message = IncomingMessage(
        kind=MessageKind.BUTTON_PRESS, chat_id="c", chat_type=ChatType.GROUP, sender_id="s",
        external_id="e", received_at=datetime.now(timezone.utc), callback_ref=f"1/{_TOKEN}")
    assert message.callback_ref.endswith(_TOKEN) and _TOKEN not in repr(message)


@pytest.mark.parametrize("text", [
    "https://a-very-long-host-name-with-digits-1234567890.example/v2/bot/message/push",
    "/api/v1/statuses",
    "/bot***/answerCallbackQuery",
    r"C:\work\module_with_a_long_name_1234567890\adapters\network.py failed",
    "could not read tests/test_a_file_with_a_long_name_2026.py",
])
def test_what_is_no_token_is_left_as_it_is(text: str) -> None:
    assert redact_secrets(text) == text


_FAR = 4_070_908_800_000  # 2099


def _line(*events: dict) -> list:
    body = json.dumps({"destination": "Uacct", "events": [
        {"source": {"type": "user", "userId": "U1"}, "mode": "active", **event}
        for event in events]})
    return _read(body)


def _read(body: str) -> list:
    adapter = desk.LineNetwork(desk.line.check_doubles())
    return list(asyncio.run(adapter.receive({}, body.encode())))


def _message(**extra: object) -> dict:
    return {"type": "message", "message": {"type": "text", "id": "m2", "text": "stop"}, **extra}


@pytest.mark.parametrize("stamp", [_FAR, 253402300799000, 10**30, "soon", None])
def test_a_wrong_time_is_now_and_costs_no_event(stamp: object) -> None:
    before = datetime.now(timezone.utc)
    found = _line(
        _message(timestamp=stamp),
        {"type": "unsend", "timestamp": stamp, "unsend": {"messageId": "m1"}},
        {"type": "unfollow", "timestamp": stamp, "webhookEventId": "e1"},
        _message(timestamp=1_700_000_000_000),
    )
    after = datetime.now(timezone.utc)
    assert [(item.kind, item.external_id) for item in found] == [
        ("line.message", "m2"), ("line.unsend", "m1"), ("line.unfollow", "e1"),
        ("line.message", "m2")]
    assert all(before <= item.occurred_at <= after for item in found[:3])
    assert found[0].reply_window_ends_at <= after + timedelta(days=7)
    assert found[3].occurred_at.timestamp() == 1_700_000_000


def test_a_block_sent_again_with_a_wrong_time_is_not_a_new_block() -> None:
    """Now would be later than what the person did since. A deletion has no such order."""
    again = {"timestamp": None, "deliveryContext": {"isRedelivery": True}}
    found = _line(
        {"type": "unfollow", "webhookEventId": "e1", **again},
        {"type": "unsend", "unsend": {"messageId": "m1"}, **again},
    )
    assert [item.kind for item in found] == ["line.unsend"]


def test_a_number_too_long_to_read_costs_no_other_event() -> None:
    body = (
        '{"destination": "Uacct", "events": [{"type": "message", "timestamp": ' + "9" * 5000
        + '}, {"type": "unsend", "timestamp": 1700000000000, "mode": "active", '
        '"source": {"type": "user", "userId": "U1"}, "unsend": {"messageId": "m1"}}]}')
    assert [item.external_id for item in _read(body)] == ["m1"]
