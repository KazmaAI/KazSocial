"""The module's own checks. No socket, no database; every word is made up."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.security.ports import OutboundRequest
from kazsocial_youtube_network.adapters.network import YoutubeNetwork, _next_reset
from kazsocial_youtube_network.simulator import YouTubeSimulator


def _ctx():
    return SimpleNamespace(tenant_id=uuid4())


def test_floors_need_consent_and_a_person_who_wrote() -> None:
    class Stored:
        def __init__(self, value):
            self.answer = value

        async def value(self, ctx, setting_id):
            return self.answer

    def verdicts(consent, kind):
        adapter = YoutubeNetwork({"settings": Stored(consent)})
        proposed = SimpleNamespace(answered_kind=kind)
        return [item.allowed for item in asyncio.run(adapter.check(_ctx(), proposed))]

    assert verdicts("given", "conversations.mention") == [True, True]
    assert verdicts(None, "conversations.mention") == [False, True]
    assert verdicts("given", None) == [True, False]


def test_one_quota_serves_every_organisation_and_returns_next_day() -> None:
    now = datetime(2026, 12, 24, 12, tzinfo=timezone.utc).timestamp()
    adapter = YoutubeNetwork({"daily_units": 60, "reserve_units": 0, "now": now})
    adapter._spend(50, send=True)  # one organisation replies
    with pytest.raises(RefusedBeforeEffect) as caught:  # another has 10 units left
        adapter._spend(50, send=True)
    assert caught.value.not_before == datetime(2026, 12, 25, 8, tzinfo=timezone.utc)
    assert _next_reset(datetime(2026, 7, 1, 12, tzinfo=timezone.utc)).hour == 7


def test_a_reply_without_a_permit_asks_nothing() -> None:
    sim = YouTubeSimulator()
    adapter = YoutubeNetwork({"http": sim})
    content = SimpleNamespace(text="made-up", extras={})
    result = asyncio.run(adapter.reply(_ctx(), object(), uuid4(), "c1", content))
    assert result.outcome is Outcome.REFUSED
    assert sim.calls == []


def test_the_simulator_refuses_a_stale_page_token() -> None:
    sim = YouTubeSimulator()
    sim.add_channel("UC-made-up", "madeup")
    sim.page_size = 1
    sim.add_comment("UC-made-up", "a", "Made up.")
    sim.add_comment("UC-made-up", "b", "Made up.")

    async def ask(token: str):
        url = ("http://127.0.0.1/commentThreads?allThreadsRelatedToChannelId=UC-made-up"
               + (f"&pageToken={token}" if token else ""))
        return await sim.request(None, OutboundRequest(
            method="GET", url=url, headers={"authorization": "Bearer x"}))

    first = asyncio.run(ask(""))
    assert b"nextPageToken" in first.body
    sim.generation += 1
    assert b"invalidPageToken" in asyncio.run(ask("0:1")).body
