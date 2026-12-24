"""Kuwait Mobile ID from the Public Authority for Civil Information: the person approves the sign-in in the
app.

Staff sign-in only; never used to identify the people the agent talks to on X.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import ExternalIdentity, FederatedStart, FederationPort, SsoConnection


class KuwaitMobileId(Adapter, FederationPort):
    """Kuwait Mobile ID from the Public Authority for Civil Information: the person approves the sign-in in
    the app.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.national.kw_mobile_id"

    async def begin(
        self, connection: SsoConnection, return_to: str, login_hint: str | None = None
    ) -> FederatedStart:
        self._not_wired()

    async def complete(
        self, connection: SsoConnection, flow_id: str, params: Mapping[str, str]
    ) -> ExternalIdentity:
        self._not_wired()

    async def poll(self, connection: SsoConnection, flow_id: str) -> ExternalIdentity | None:
        self._not_wired()

    async def service_provider_metadata(self, connection: SsoConnection) -> str:
        self._not_wired()

    async def refresh_provider_metadata(self, connection: SsoConnection) -> None:
        self._not_wired()

    async def logout_url(
        self, connection: SsoConnection, subject: str, session_hint: str | None
    ) -> str | None:
        self._not_wired()

    async def handle_logout(self, connection: SsoConnection, params: Mapping[str, str]) -> tuple[str, ...]:
        self._not_wired()

    async def test_connection(self, ctx: Context, connection: SsoConnection) -> tuple[str, ...]:
        self._not_wired()
