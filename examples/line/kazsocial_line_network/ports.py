"""The record this network stores, and the port that writes it."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.security.ports import SecretRef


@dataclass(frozen=True, slots=True)
class LineAccount:
    """``line_accounts``: the vault reference of one account's channel access token."""

    id: str
    tenant_id: str
    account_id: str
    access_token_ref: str


class LinePort(Port):
    """What only LINE needs: which vault secret is an account's access token."""

    @abstractmethod
    async def save_token_ref(
        self, ctx: Context, account_id: ConnectedAccountId, ref: SecretRef,
    ) -> None:
        """Keep the reference of the account's channel access token. It calls no platform."""
