"""What WhatsApp alone stores, and the port that writes it. The shared account is ``conv_accounts``."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import NewType
from uuid import UUID

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.security.ports import SecretRef

WhatsAppAccountId = NewType("WhatsAppAccountId", UUID)


@dataclass(frozen=True, slots=True)
class WhatsAppAccountRecord:
    """``whatsapp_account_details``: what WhatsApp alone stores for one account.

    messaging_account_id owns the number.
    The phone number id is conv_accounts.external_id.
    """

    id: WhatsAppAccountId
    messaging_account_id: str
    network: str = "whatsapp.network"
    connected_by: MemberId | None = None
    disconnected_at: datetime | None = None
    #: The vault reference of the access token, never the token.
    access_token_ref: UUID | None = None


class WhatsAppPort(Port):
    """What only WhatsApp needs: the number's owner and which secret is its token."""

    @abstractmethod
    async def save_account_details(
        self, ctx: Context, account_id: ConnectedAccountId, messaging_account_id: str,
        token: SecretRef,
    ) -> None:
        """Keep the Messaging account id and the token's reference. It calls no platform."""
