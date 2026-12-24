"""Consent: recorded with its evidence, withdrawn at any time, checked before use."""

from __future__ import annotations

import logging

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import ConsentRecord, DataSubject, PrivacyStorePort

logger = logging.getLogger(__name__)


class ConsentService:
    """The one answer to "may this person's data be used for this purpose?" where consent is the basis."""

    def __init__(self, store: PrivacyStorePort) -> None:
        self._store = store

    async def grant(self, ctx: Context, record: ConsentRecord) -> None:
        """Record consent and its evidence; write ``consent.recorded``."""
        not_wired("privacy.consent.grant")

    async def withdraw(self, ctx: Context, subject: DataSubject, purpose: str, *, method: str) -> None:
        """Record a withdrawal; uses that relied on it stop; write ``consent.withdrawn``."""
        not_wired("privacy.consent.withdraw")

    async def has_consent(self, ctx: Context, subject: DataSubject, purpose: str) -> bool:
        """Whether the latest record for *purpose* is a grant."""
        not_wired("privacy.consent.check")
