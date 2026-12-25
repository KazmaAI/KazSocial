"""The Web Risk key over the API: it goes in once and never comes back. Fakes only."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.modules.moderation.services.web_risk import WebRiskState
from test_start import run
from test_web_api import _app, _call

VERSION = datetime(2026, 1, 2, tzinfo=timezone.utc)


class Service:
    async def state(self, ctx):
        return WebRiskState(True, True, VERSION)


def test_the_state_carries_no_key_and_its_version() -> None:
    async def scenario() -> None:
        status, headers, body = await _call(
            _app(web_risk=Service()), "GET", "/v1/moderation/web-risk")
        assert status == 200 and set(body) == {"key_set", "in_use", "version"}
        assert headers["etag"] == f'"{VERSION.isoformat()}"'

    run(scenario())
