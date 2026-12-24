"""Round nine: what the review found in the shipped examples. Findings 1 and 6."""

from __future__ import annotations

import asyncio
import json
import logging

import pytest

import test_round7_desk as desk
from kazsocial.modules.security.adapters.http import _arm_logs
from kazsocial.modules.security.ports import OutboundRequest, redact_secrets

_TOKEN = "aW50ZXJhY3Rpb246MTIzNDU2Nzg5MDpNYWRlVXA"  # made up
_CALLBACK = f"https://discord.example/api/v10/interactions/41771983423143937/{_TOKEN}/callback"


def test_a_discord_interaction_token_is_in_no_log_and_no_repr(caplog) -> None:
    log = _arm_logs()
    with caplog.at_level(logging.INFO):
        log.info("http %s %s", "POST", _CALLBACK)
        logging.getLogger("httpx").info("HTTP Request: %s %s", "POST", _CALLBACK)
    assert len(caplog.messages) == 2
    for line in (*caplog.messages, repr(OutboundRequest("POST", _CALLBACK)),
                 redact_secrets(_CALLBACK.split("discord.example", 1)[1])):
        assert _TOKEN not in line and "/callback" in line, line


@pytest.mark.parametrize("text", [
    "https://a-very-long-host-name-with-digits-1234567890.example/v2/bot/message/push",
    "/api/v1/statuses",
    "/bot***/answerCallbackQuery",
    r"C:\work\module_with_a_long_name_1234567890\adapters\network.py failed",
    "could not read tests/test_a_file_with_a_long_name_2026.py",
])
def test_what_is_no_token_is_left_as_it_is(text: str) -> None:
    assert redact_secrets(text) == text


@pytest.mark.parametrize("stamp", [253402300799000, 10**30, "soon", None])
def test_a_wrong_time_costs_no_unsend(stamp: object) -> None:
    """One event with a time too late to count from never hides the others."""
    source = {"type": "user", "userId": "U1"}
    events = [
        {"type": "message", "timestamp": stamp, "source": source, "mode": "active",
         "message": {"type": "text", "id": "m2", "text": "hi"}},
        {"type": "unsend", "timestamp": stamp, "source": source, "mode": "active",
         "unsend": {"messageId": "m1"}},
    ]
    body = json.dumps({"destination": "Uacct", "events": events}).encode()
    adapter = desk.LineNetwork(desk.line.check_doubles())
    found = asyncio.run(adapter.receive({}, body))
    assert [(item.kind, item.external_id) for item in found] == [("line.unsend", "m1")]
