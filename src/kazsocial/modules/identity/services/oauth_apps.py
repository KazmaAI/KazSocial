"""Third-party apps that act for members through OAuth 2.0."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.identity.ports import OAuthClient, OAuthClientId, OAuthGrantId, OAuthServerPort


class OAuthAppService:
    """Registers apps, records members' consent and takes it back."""

    def __init__(self, oauth: OAuthServerPort) -> None:
        self.oauth = oauth

    async def register_app(self, ctx: Context, client: OAuthClient) -> tuple[OAuthClient, str | None]:
        """Register a third-party app; a confidential app's secret is shown once."""
        not_wired("identity.oauth.apps")

    async def consent(
        self,
        ctx: Context,
        client_id: OAuthClientId,
        scopes: frozenset[str],
        redirect_uri: str,
        code_challenge: str,
    ) -> str:
        """A member grants an app some of their own permissions; return the redirect with the code."""
        not_wired("identity.oauth.consent")

    async def approve_device(self, ctx: Context, user_code: str) -> None:
        """A member approves the command line or a device by its code."""
        not_wired("identity.oauth.device")

    async def revoke_app_access(self, ctx: Context, grant_id: OAuthGrantId) -> None:
        """Take back an app's access and end its tokens."""
        not_wired("identity.oauth.grants")

    async def allow_dynamic_registration(self, ctx: Context, allowed: bool) -> None:
        """Let apps (such as agent clients) register themselves; off by default."""
        not_wired("identity.oauth.dynamic_registration")
