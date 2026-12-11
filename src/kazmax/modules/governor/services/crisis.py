"""Crisis mode: every reply approved, holding statements only, campaigns paused.

It is lighter than the stop-all switch (the effects area), which stops all
posting at once.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Locale
from kazmax.kernel.ids import WorkspaceId
from kazmax.modules.governor.ports import CrisisLevel, CrisisMode, PolicyStorePort


class CrisisService:
    """Declares and ends crisis mode, and says what it allows."""

    def __init__(self, store: PolicyStorePort) -> None:
        self._store = store

    async def declare(self, ctx: Context, workspace_id: WorkspaceId, level: CrisisLevel, note: str) -> None:
        """Enter a crisis level; the member who declared it is recorded."""
        not_wired("governor.crisis.declare")

    async def stand_down(self, ctx: Context, workspace_id: WorkspaceId) -> None:
        """Return to normal."""
        not_wired("governor.crisis.stand_down")

    async def current(self, ctx: Context, workspace_id: WorkspaceId) -> CrisisMode:
        """The workspace's crisis level now."""
        not_wired("governor.crisis")

    async def holding_statement(self, ctx: Context, workspace_id: WorkspaceId, locale: Locale) -> str:
        """The approved holding statement for the crisis, in *locale*."""
        not_wired("governor.crisis.holding_statement")
