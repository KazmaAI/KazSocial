"""What WhatsApp alone stores. The shared account is ``conv_accounts``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import NewType
from uuid import UUID

from kazsocial.kernel.ids import MemberId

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
