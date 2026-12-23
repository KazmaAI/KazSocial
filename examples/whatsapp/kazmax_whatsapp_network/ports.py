"""Records this network stores, and the port those records belong to."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass

from kazmax.kernel.base import Port
from kazmax.kernel.context import Context
from kazmax.modules.conversations.ports import ConnectedAccountId


@dataclass(frozen=True, slots=True)
class WhatsappToken:
    """``wacloud_tokens``: the vault reference of one account's access token."""

    id: str
    tenant_id: str
    account_id: str
    secret_ref: str


@dataclass(frozen=True, slots=True)
class WhatsappDelivery:
    """``wacloud_deliveries``: what Meta later said about one sent message."""

    id: str
    tenant_id: str
    account_id: str
    external_id: str
    status: str
    recorded_at: str
    effect_id: str | None = None
    error_code: int | None = None


class WhatsappPort(Port):
    """What only WhatsApp has: a console token, and delivery statuses."""

    @abstractmethod
    async def save_token_ref(
        self, ctx: Context, account_id: ConnectedAccountId, secret_ref: str,
    ) -> None:
        """Keep the ``secret://`` reference of the account's access token."""

    @abstractmethod
    async def record_statuses(
        self, ctx: Context, account_id: ConnectedAccountId,
        headers: Mapping[str, str], body: bytes,
    ) -> int:
        """Keep the delivery statuses of a signed webhook. The route calls this."""

    @abstractmethod
    async def failed_deliveries(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> tuple[WhatsappDelivery, ...]:
        """Messages Meta accepted and then could not deliver."""
