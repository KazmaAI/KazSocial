"""Legal holds, and the one answer to "does keeping or deleting win here?"."""

from __future__ import annotations

import logging

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import (
    DataClass,
    DataSubject,
    HoldId,
    HoldPrecedence,
    LegalHoldRecord,
    PrivacyStorePort,
)

logger = logging.getLogger(__name__)


class LegalHoldService:
    """Places and releases holds, and decides between a hold and a deletion."""

    def __init__(self, store: PrivacyStorePort) -> None:
        self._store = store

    async def place(self, ctx: Context, hold: LegalHoldRecord) -> HoldId:
        """Place a hold on data classes or one subject; write ``legal_hold.placed``."""
        not_wired("privacy.legal_holds.place")

    async def release(self, ctx: Context, hold_id: HoldId, *, reason: str) -> None:
        """Release a hold; write ``legal_hold.released``."""
        not_wired("privacy.legal_holds.release")

    async def decide(
        self, ctx: Context, data_class: DataClass, subject: DataSubject | None
    ) -> HoldPrecedence:
        """Whether a hold keeps this data from a deletion, by the tenant's rule; the decision is audited."""
        not_wired("privacy.legal_holds.precedence")
