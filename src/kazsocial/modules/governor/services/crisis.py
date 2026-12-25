"""Crisis mode: every reply approved, holding statements only, campaigns paused.

It is lighter than the stop-all switch (the effects area), which stops all
posting at once.
"""

from __future__ import annotations

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.governor.ports import CrisisLevel, CrisisMode, PolicyStorePort


class CrisisService:
    """Declares and ends crisis mode, and says what it allows."""

    def __init__(self, store: PolicyStorePort) -> None:
        self._store = store

    async def declare(self, ctx: Context, workspace_id: WorkspaceId, level: CrisisLevel, note: str) -> None:
        """Enter a crisis level; the member who declared it is recorded and staff are told.

        From the next decision, and again for one already waiting: ``watch``
        needs a person for every send, ``active`` lets no send out.
        """
        ctx.require("crisis.activate")
        if level not in (CrisisLevel.WATCH, CrisisLevel.ACTIVE):
            raise ConfigError("Declare watch or active. أعلن المراقبة أو الأزمة.")
        member = ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None
        if member is None:
            raise NotPermitted("crisis.activate")
        await self._store.set_crisis_mode(
            ctx, CrisisMode(workspace_id, level, declared_by=member, note=note))

    async def stand_down(self, ctx: Context, workspace_id: WorkspaceId) -> None:
        """Return to normal. What was held for a person still waits for one."""
        ctx.require("crisis.activate")
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("crisis.activate")
        await self._store.set_crisis_mode(ctx, CrisisMode(workspace_id, CrisisLevel.NONE))

    async def current(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        """The workspace's crisis level now."""
        ctx.require("escalation.view")
        return await self._store.crisis_mode(ctx, workspace_id)

    async def holding_statement(self, ctx: Context, workspace_id: WorkspaceId, locale: Locale) -> str:
        """The approved holding statement for the crisis, in *locale*."""
        not_wired("governor.crisis.holding_statement")
