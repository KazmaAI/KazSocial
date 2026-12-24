"""Records this network stores, and the port those records belong to.

Sends stay on NetworkPort. This port is only where a token's vault reference is kept.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context


@dataclass(frozen=True, slots=True)
class InstagramToken:
    """``igdm_tokens``: the vault reference of one account's access token."""

    id: str
    tenant_id: str
    account_id: str
    token_ref: str


class InstagramPort(Port):
    """Keep the reference of an account's token. The token itself is in the vault."""

    @abstractmethod
    async def save_token_ref(self, ctx: Context, account_id: str, token_ref: str) -> None:
        """Store or replace the reference."""
