"""Offboarding: an organisation leaves with all of its data, then its data is erased.

Legal holds still apply. Tenant routes, cache entries, objects, vectors and outside copies are reached
too, and a deletion receipt is written under the platform tenant.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import DeletionReceipt, ErasurePort, PrivacyStorePort

logger = logging.getLogger(__name__)


class OffboardingService:
    """Exports and erases a whole organisation."""

    def __init__(self, store: PrivacyStorePort, erasers: Sequence[ErasurePort]) -> None:
        self._store = store
        self._erasers = erasers

    async def export_all(self, ctx: Context) -> AsyncIterator[bytes]:
        """Every table of the tenant, its objects and its audit log, as one archive."""
        not_wired("privacy.offboarding.export")

    async def erase_tenant(self, ctx: Context, *, confirm_slug: str) -> DeletionReceipt:
        """Erase everything of the tenant that no hold keeps; write ``tenant.offboarded``."""
        not_wired("privacy.offboarding.erase")
