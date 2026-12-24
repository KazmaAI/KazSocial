"""The record of processing activities: what personal data is processed, why, and on what basis."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import PrivacyStorePort, ProcessingActivity

logger = logging.getLogger(__name__)


class ProcessingRecordService:
    """Keeps and exports the record of processing activities, pre-filled from the table register."""

    def __init__(self, store: PrivacyStorePort) -> None:
        self._store = store

    async def activities(self, ctx: Context) -> list[ProcessingActivity]:
        """The record, with KazSocial's own activities filled in."""
        not_wired("privacy.ropa.export")

    async def export(self, ctx: Context, *, fmt: str = "csv") -> AsyncIterator[bytes]:
        """The record as CSV or JSON, in English and Arabic, for the regulator."""
        not_wired("privacy.ropa.export")
