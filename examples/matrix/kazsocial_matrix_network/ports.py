"""What only this network has: the credentials of each connected account."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context


@dataclass(frozen=True, slots=True)
class MatrixToken:
    """``matrix_tokens``: the vault reference of one account's credentials."""

    id: str
    tenant_id: str
    account_id: str
    token_ref: str


class MatrixPort(Port):
    """Keep the vault reference of an account's credentials.

    The secret it names holds ``{"homeserver": url, "token": access_token}``, or
    the access token alone when ``module_config`` gives ``base_url``.
    """

    @abstractmethod
    async def save_token_ref(self, ctx: Context, account_id: str, token_ref: str) -> None:
        """Store or replace the reference for one account."""
