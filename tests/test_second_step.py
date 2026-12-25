"""An organisation that asks a second step keeps a password-only session out: fakes only."""

from __future__ import annotations

from types import SimpleNamespace

from kazsocial.modules.identity.ports import AccessPolicies, MfaPolicy
from test_start import run
from test_web_api import _app, _call


class Policies:
    def __init__(self, required: bool) -> None:
        self.required = required

    async def get_policies(self, ctx):
        return AccessPolicies(mfa=MfaPolicy(required=self.required))


def _asked(required: bool):
    return _app(sign_in=SimpleNamespace(policies=Policies(required)))


def test_a_session_without_a_second_step_is_refused_where_one_is_asked() -> None:
    async def scenario() -> None:
        status, _, body = await _call(_asked(True), "GET", "/v1/members")
        assert (status, body["code"]) == (403, "second_step_required")

    run(scenario())


def test_nothing_changes_where_none_is_asked() -> None:
    async def scenario() -> None:
        _, _, body = await _call(_asked(False), "GET", "/v1/members")
        assert body.get("code") != "second_step_required"

    run(scenario())
