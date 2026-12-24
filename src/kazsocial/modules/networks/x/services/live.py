"""Live video on X: broadcasts scheduled, started, ended and moderated."""

from __future__ import annotations

from datetime import timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.governor.ports import KillSwitchPort
from kazsocial.modules.effects.ports import EffectJournalPort
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XBroadcastInfo, XBroadcastRef, XBroadcastRequest, XPage, XUserRef,
)


class XLiveService:
    """Runs live broadcasts for an account, for example a press conference."""

    def __init__(self, api: XApiPort, journal: EffectJournalPort, kill_switches: KillSwitchPort) -> None:
        self._api = api
        self._journal = journal
        self._kill_switches = kill_switches

    async def schedule(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRequest,
    ) -> EffectResult:
        """Schedule a broadcast."""
        not_wired("x.workflow.live.schedule")

    async def go_live(self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef) -> EffectResult:
        """Start a scheduled broadcast."""
        not_wired("x.workflow.live.start")

    async def end(self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef) -> EffectResult:
        """End a broadcast."""
        not_wired("x.workflow.live.end")

    async def broadcasts(self, ctx: Context, account_id: XAccountId) -> XPage[XBroadcastInfo]:
        """Broadcasts of the account."""
        not_wired("x.workflow.live.list")

    async def chat(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, text: str,
    ) -> EffectResult:
        """Write in the chat."""
        not_wired("x.workflow.live.chat")

    async def moderate(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, x_user: XUserRef, *,
        duration: timedelta | None = None,
    ) -> EffectResult:
        """Mute or time out a viewer in the chat."""
        not_wired("x.workflow.live.moderate")
