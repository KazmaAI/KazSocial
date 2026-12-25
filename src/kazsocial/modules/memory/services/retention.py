"""Retention per memory data class, and how it meets legal holds.

Retention rules and legal holds are the privacy area's (one answer per
decision); this service applies them to memory's own data classes.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from kazsocial.kernel.context import Context
from kazsocial.modules.memory.ports import ForgetLedgerPort, MemoryDataClass, MemoryLifecyclePort
from kazsocial.modules.privacy.ports import (
    DataClass,
    HoldPrecedence,
    PrivacyStorePort,
    RetentionAction,
    RetentionRule,
)


class MemoryRetentionService:
    """Removes memory past its retention, unless a legal hold wins."""

    def __init__(
        self, lifecycle: MemoryLifecyclePort, ledger: ForgetLedgerPort, privacy: PrivacyStorePort
    ) -> None:
        self._lifecycle = lifecycle
        self._ledger = ledger
        self._privacy = privacy

    async def _rule(self, ctx: Context) -> RetentionRule | None:
        rules = await self._privacy.retention_rules(ctx)
        return next((r for r in rules if r.data_class is DataClass.AUDIENCE_MEMORY), None)

    async def apply_retention(self, ctx: Context, data_class: MemoryDataClass, now: datetime) -> int:
        """Remove *data_class* older than its rule allows; the count removed."""
        rule = await self._rule(ctx)
        if rule is None or rule.keep_days is None or rule.action not in (
            RetentionAction.DELETE, RetentionAction.ANONYMISE
        ):
            return 0
        return await self._lifecycle.expire_memory(
            ctx, data_class, now - timedelta(days=rule.keep_days))

    async def held(self, ctx: Context, data_class: MemoryDataClass) -> bool:
        """Whether a legal hold keeps *data_class* now, as the privacy area decides."""
        rule = await self._rule(ctx)
        if rule is not None and rule.precedence is HoldPrecedence.DELETION_WINS:
            return False
        return any(
            not hold.data_classes or DataClass.AUDIENCE_MEMORY in hold.data_classes
            for hold in await self._privacy.active_holds(ctx)
        )
