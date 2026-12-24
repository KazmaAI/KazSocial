"""Retention: rules per data class, applied by a sweep that respects legal holds."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.privacy.ports import ErasurePort, ErasureReport, PrivacyStorePort, RetentionRule

logger = logging.getLogger(__name__)


class RetentionService:
    """Sets retention rules and applies them through every area's eraser."""

    def __init__(self, store: PrivacyStorePort, erasers: Sequence[ErasurePort]) -> None:
        self._store = store
        self._erasers = erasers

    async def set_rule(self, ctx: Context, rule: RetentionRule) -> None:
        """Store the rule for one data class; the change is audited."""
        not_wired("privacy.retention.set")

    async def sweep(self, ctx: Context, *, now: datetime) -> list[ErasureReport]:
        """Act on everything past its retention, skipping held data; write ``retention.applied``."""
        not_wired("privacy.retention.sweep")
