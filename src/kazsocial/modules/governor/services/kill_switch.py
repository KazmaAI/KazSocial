"""The stop-all switch: one action pauses every post and reply, for a crisis."""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import KillScope, KillSwitch, KillSwitchId, KillSwitchPort


class KillSwitchService:
    """Engages, releases and checks the stop-all switch."""

    def __init__(self, switches: KillSwitchPort) -> None:
        self.switches = switches

    async def engage(
        self,
        ctx: Context,
        scope: KillScope,
        reason: str,
        scope_id: UUID | None = None,
        action: str | None = None,
    ) -> KillSwitch:
        """Stop everything in a scope now; queued posts stay queued and every owner is told."""
        not_wired("approvals.kill_switch.engage")

    async def release(self, ctx: Context, switch_id: KillSwitchId, reason: str) -> KillSwitch:
        """Let a scope act again; a policy may require a second person to agree."""
        not_wired("approvals.kill_switch.release")

    async def check(
        self,
        ctx: Context,
        action: str,
        workspace_id: WorkspaceId | None,
        account_id: ConnectedAccountId | None,
        autonomous: bool,
    ) -> None:
        """Raise ``KillSwitchEngaged`` when the action is stopped. Called before every outward action."""
        not_wired("approvals.kill_switch.check")

    async def engage_from_chat(
        self, ctx: Context, scope: KillScope, scope_id: UUID | None, reason: str
    ) -> KillSwitch:
        """The /stopall chat command: engage from a linked member's own chat, after a confirmation."""
        not_wired("approvals.kill_switch.chat_command")

    async def status(self, ctx: Context) -> tuple[KillSwitch, ...]:
        """What is stopped now."""
        not_wired("approvals.kill_switch.status")

    async def history(self, ctx: Context, page: PageRequest) -> PageOf[KillSwitch]:
        """Every engagement and release, with who and why."""
        not_wired("approvals.kill_switch.status")
