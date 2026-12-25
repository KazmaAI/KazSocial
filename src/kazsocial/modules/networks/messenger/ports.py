"""What Messenger alone stores. The shared account is ``conv_accounts``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import NewType
from uuid import UUID

from kazsocial.kernel.ids import MemberId

MessengerAccountId = NewType("MessengerAccountId", UUID)


@dataclass(frozen=True, slots=True)
class MessengerAccountRecord:
    """``messenger_account_details``: what Messenger alone stores for one account.

    The Page id is conv_accounts.external_id.
    """

    id: MessengerAccountId
    network: str = "messenger.network"
    connected_by: MemberId | None = None
    disconnected_at: datetime | None = None
    #: The vault reference of the Page access token.
    token_ref: UUID | None = None
