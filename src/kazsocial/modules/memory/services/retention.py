"""Retention per memory data class, and how it meets legal holds.

Retention rules and legal holds are the privacy area's (one answer per
decision); this service applies them to memory's own data classes.
"""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.memory.ports import ForgetLedgerPort, MemoryDataClass, MemoryLifecyclePort
from kazsocial.modules.privacy.ports import PrivacyStorePort


class MemoryRetentionService:
    """Removes memory past its retention, unless a legal hold wins."""

    def __init__(
        self, lifecycle: MemoryLifecyclePort, ledger: ForgetLedgerPort, privacy: PrivacyStorePort
    ) -> None:
        self._lifecycle = lifecycle
        self._ledger = ledger
        self._privacy = privacy

    async def apply_retention(self, ctx: Context, data_class: MemoryDataClass, now: datetime) -> int:
        """Remove *data_class* older than its rule allows; the count removed."""
        not_wired("memory.retention")

    async def held(self, ctx: Context, data_class: MemoryDataClass) -> bool:
        """Whether a legal hold keeps *data_class* now, as the privacy area decides."""
        not_wired("memory.retention.legal_hold")
