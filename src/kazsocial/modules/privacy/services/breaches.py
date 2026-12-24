"""The breach register, and notice to the authority and to people within the law's deadline."""

from __future__ import annotations

import logging
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import BreachRecord, PrivacyStorePort

logger = logging.getLogger(__name__)


class BreachService:
    """Records breaches and tracks the notices the tenant's law profile requires."""

    def __init__(self, store: PrivacyStorePort) -> None:
        self._store = store

    async def record(self, ctx: Context, breach: BreachRecord) -> UUID:
        """Record a breach; the deadline clock starts at detection; write ``breach.recorded``."""
        not_wired("privacy.breach.record")

    async def notify_authority(self, ctx: Context, breach_id: UUID, *, reference: str) -> None:
        """Record that the authority was told, and when; alert while the deadline is open."""
        not_wired("privacy.breach.notify")
