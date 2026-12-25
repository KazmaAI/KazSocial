"""The key and the switch of Google Web Risk: the one way for the web and the command line.

A key goes to the vault once and is never read back. A change names the version
it changes, and the store writes the audit line in the same transaction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.modules.moderation.ports import LinkKeys
from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue

_log = logging.getLogger(__name__)
_MOST_KEY: Final = 200


@dataclass(frozen=True, slots=True)
class WebRiskState:
    """Whether a key is stored, whether it is used now, and the version to change."""

    key_set: bool
    in_use: bool
    version: datetime | None


def _may(ctx: Context, permission: str) -> None:
    if ctx.actor.kind is not ActorKind.SYSTEM:  # the command line acts as the system
        ctx.require(permission)


class WebRiskService:
    """``keys`` keeps the reference; ``vault`` keeps the key."""

    def __init__(self, keys: LinkKeys, vault) -> None:
        self._keys = keys
        self._vault = vault

    async def state(self, ctx: Context) -> WebRiskState:
        _may(ctx, "moderation.view")
        stored = await self._keys.web_risk_key(ctx)
        if stored is None:
            return WebRiskState(False, False, None)
        return WebRiskState(True, await self._keys.web_risk_in_use(ctx) is not None, stored.version)

    async def set_key(
        self, ctx: Context, key: str, version: datetime | None = None,
    ) -> datetime:
        """Turn Web Risk on with *key*, or replace the key of *version*."""
        _may(ctx, "moderation.manage")
        key = key.strip()
        if not key or len(key) > _MOST_KEY or any(char.isspace() for char in key):
            raise RefusedBeforeEffect(
                "That is not an API key. هذا ليس مفتاح واجهة برمجية.", reason="key")
        old = await self._keys.web_risk_key(ctx)
        ref = await self._vault.put(
            ctx, f"moderation/web_risk/{new_id()}", SecretValue(key), purpose="moderation.api_key")
        try:
            saved = await self._keys.save_web_risk_key(ctx, ref.id, version)
        except RefusedBeforeEffect:
            await self._destroy(ctx, ref)
            raise
        if old is not None:
            await self._destroy(ctx, SecretRef(SecretRefId(old.ref)))
        return saved

    async def turn_off(self, ctx: Context, version: datetime) -> None:
        """Stop sending addresses to Google and destroy the key."""
        _may(ctx, "moderation.manage")
        ref = await self._keys.remove_web_risk_key(ctx, version)
        await self._destroy(ctx, SecretRef(SecretRefId(ref)))

    async def _destroy(self, ctx: Context, ref: SecretRef) -> None:
        try:
            await self._vault.delete(ctx, ref)
        except Exception as exc:  # noqa: BLE001 - the change itself is made
            _log.warning("An old Web Risk key was not destroyed: %s", type(exc).__name__)
