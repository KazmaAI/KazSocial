"""KazSocial as an OAuth 2.0 authorisation server following OAuth 2.1 practice: PKCE (RFC 7636), dynamic
registration (RFC 7591), introspection (RFC 7662), revocation (RFC 7009), metadata (RFC 8414) and the
device grant (RFC 8628), through authlib."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import (
    OAuthClient,
    OAuthClientId,
    OAuthGrant,
    OAuthGrantId,
    OAuthServerPort,
)


class BuiltinOAuthServer(Adapter, OAuthServerPort):
    """KazSocial as an OAuth 2.0 authorisation server following OAuth 2.1 practice: PKCE (RFC 7636), dynamic
    registration (RFC 7591), introspection (RFC 7662), revocation (RFC 7009), metadata (RFC 8414) and the
    device grant (RFC 8628), through authlib.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.oauth.server"

    async def register_client(self, ctx: Context, client: OAuthClient) -> tuple[OAuthClient, str | None]:
        self._not_wired()

    async def list_clients(self, ctx: Context, page: PageRequest) -> PageOf[OAuthClient]:
        self._not_wired()

    async def update_client(self, ctx: Context, client: OAuthClient) -> OAuthClient:
        self._not_wired()

    async def rotate_client_secret(self, ctx: Context, client_id: OAuthClientId) -> str:
        self._not_wired()

    async def delete_client(self, ctx: Context, client_id: OAuthClientId) -> None:
        self._not_wired()

    async def register_dynamic(self, metadata: Mapping[str, object]) -> Mapping[str, object]:
        self._not_wired()

    async def validate_authorization(self, params: Mapping[str, str]) -> Mapping[str, object]:
        self._not_wired()

    async def issue_authorization_code(
        self,
        ctx: Context,
        client_id: OAuthClientId,
        scopes: frozenset[str],
        redirect_uri: str,
        code_challenge: str,
    ) -> str:
        self._not_wired()

    async def token(self, form: Mapping[str, str]) -> Mapping[str, object]:
        self._not_wired()

    async def device_authorization(self, form: Mapping[str, str]) -> Mapping[str, object]:
        self._not_wired()

    async def approve_device(self, ctx: Context, user_code: str, scopes: frozenset[str]) -> None:
        self._not_wired()

    async def introspect(self, token: str) -> Mapping[str, object]:
        self._not_wired()

    async def revoke(self, token: str) -> None:
        self._not_wired()

    async def server_metadata(self) -> Mapping[str, object]:
        self._not_wired()

    async def jwks(self) -> Mapping[str, object]:
        self._not_wired()

    async def list_grants(
        self, ctx: Context, page: PageRequest, member_id: MemberId | None = None
    ) -> PageOf[OAuthGrant]:
        self._not_wired()

    async def revoke_grant(self, ctx: Context, grant_id: OAuthGrantId) -> None:
        self._not_wired()
