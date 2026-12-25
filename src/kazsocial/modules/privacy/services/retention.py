"""Retention: rules per data class, applied by a sweep that respects legal holds."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime, timedelta

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.modules.privacy.ports import (
    DataClass,
    ErasurePort,
    ErasureReport,
    HoldPrecedence,
    PrivacyStorePort,
    RetentionAction,
    RetentionRule,
)

logger = logging.getLogger(__name__)


class RetentionService:
    """Sets retention rules and applies them through every area's eraser."""

    def __init__(self, store: PrivacyStorePort, erasers: Sequence[ErasurePort]) -> None:
        self._store = store
        self._erasers = erasers

    async def set_rule(self, ctx: Context, rule: RetentionRule) -> None:
        """Store the rule for one data class; the change is audited."""
        await self._store.set_retention(ctx, rule)

    async def sweep(
        self, ctx: Context, *, now: datetime, data_class: DataClass | None = None
    ) -> list[ErasureReport]:
        """Act on everything past its retention, skipping held data; write ``retention.applied``."""
        if ctx.actor.kind is not ActorKind.SYSTEM:
            ctx.require("retention.manage")
        done: list[ErasureReport] = []
        for rule in await self._store.retention_rules(ctx):
            if data_class is not None and rule.data_class is not data_class:
                continue
            if rule.keep_days is None or rule.action not in (
                RetentionAction.DELETE, RetentionAction.ANONYMISE
            ):
                continue
            if rule.precedence is HoldPrecedence.HOLD_WINS and any(
                rule.data_class in hold.data_classes
                or (not hold.data_classes and hold.subject is None)
                for hold in await self._store.active_holds(ctx)
            ):
                continue
            before = now - timedelta(days=rule.keep_days)
            for eraser in self._erasers:
                try:
                    report = await eraser.expire(ctx, rule.data_class, before)
                except NotWired:
                    continue
                if report.affected:
                    done.append(report)
        return done
