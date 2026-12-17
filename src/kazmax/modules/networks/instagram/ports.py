"""What Instagram alone stores. The shared account is ``conv_accounts``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import NewType
from uuid import UUID

from kazmax.kernel.ids import MemberId

InstagramAccountId = NewType("InstagramAccountId", UUID)


@dataclass(frozen=True, slots=True)
class InstagramAccountRecord:
    """``instagram_account_details``: what Instagram alone stores for one account.

    page_id is the linked Page. Empty when there is no Page.
    The account id is conv_accounts.external_id.
    """

    id: InstagramAccountId
    page_id: str = ""
    network: str = "instagram.network"
    connected_by: MemberId | None = None
    disconnected_at: datetime | None = None
