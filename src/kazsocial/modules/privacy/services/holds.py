"""Legal holds, and the one answer to "does keeping or deleting win here?"."""

from __future__ import annotations

import logging

from kazsocial.kernel.context import ActorKind, Context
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
        return await self._store.place_hold(ctx, hold)

    async def release(self, ctx: Context, hold_id: HoldId, *, reason: str) -> None:
        """Release a hold; write ``legal_hold.released``."""
        await self._store.release_hold(ctx, hold_id, reason=reason)

    async def decide(
        self, ctx: Context, data_class: DataClass, subject: DataSubject | None
    ) -> HoldPrecedence:
        """Whether a hold keeps this data from a deletion, by the tenant's rule; the decision is audited."""
        if ctx.actor.kind is not ActorKind.SYSTEM:
            ctx.require("privacy.view")
        holds = await self._store.active_holds(ctx, subject=subject)
        covering = [
            hold for hold in holds
            if data_class in hold.data_classes or hold.subject is not None
            or not hold.data_classes
        ]
        if not covering:
            return HoldPrecedence.DELETION_WINS
        for rule in await self._store.retention_rules(ctx):
            if rule.data_class is data_class:
                return rule.precedence
        return HoldPrecedence.HOLD_WINS
