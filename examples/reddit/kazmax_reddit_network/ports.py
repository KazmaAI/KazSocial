"""Records this network stores, and the one call of its own."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazmax.kernel.base import Port
from kazmax.kernel.context import Context
from kazmax.modules.conversations.ports import ConnectedAccountId
from kazmax.modules.security.ports import SecretValue


@dataclass(frozen=True, slots=True)
class RedditToken:
    """``reddit_tokens``: the vault references of one account. Never a token."""

    id: str
    tenant_id: str
    account_id: str
    client_secret_ref: str
    refresh_token_ref: str
    access_token_ref: str | None = None
    expires_at: float | None = None


class RedditPort(Port):
    """Save an account's credentials. The method does not call Reddit."""

    @abstractmethod
    async def save_credentials(
        self, ctx: Context, account_id: ConnectedAccountId,
        client_secret: SecretValue, refresh_token: SecretValue,
    ) -> None:
        """Seal both in the vault and keep their references for this account."""
