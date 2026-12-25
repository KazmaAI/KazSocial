"""The stop-all switch: one action pauses every post and reply, for a crisis."""

from __future__ import annotations

import json
import logging
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, NotWired, PolicyRefused, not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import KillScope, KillSwitch, KillSwitchId, KillSwitchPort


logger = logging.getLogger(__name__)

_COLUMNS = "id, scope, scope_id, action, engaged, reason, engaged_by, engaged_at"


class KillSwitchService:
    """Engages, releases and checks the stop-all switch."""

    def __init__(self, switches: KillSwitchPort, database=None) -> None:
        self.switches = switches
        self.database = database

    async def engage(
        self,
        ctx: Context,
        scope: KillScope,
        reason: str,
        scope_id: UUID | None = None,
        action: str | None = None,
    ) -> KillSwitch:
        """Stop everything in a scope now; queued posts stay queued.

        A failed audit line never holds back a stop: it is logged.
        """
        if self.switches is None or self.database is None:
            raise NotWired("approvals.kill_switch.engage")
        await self._require(ctx, "kill_switch.engage", scope, scope_id)
        switch = await self.switches.engage(ctx, scope, reason, scope_id=scope_id, action=action)
        try:
            await self.database.transaction(ctx, self._line(ctx, "kill_switch.engage", switch.id, {
                "scope": switch.scope.value, "reason": reason}))
        except Exception as exc:  # stopped is stopped
            logger.error("A stop was engaged without its audit line: %s", type(exc).__name__)
        return switch

    async def release(self, ctx: Context, switch_id: KillSwitchId, reason: str) -> KillSwitch:
        """Let a scope act again. No audit line, no release: both or neither."""
        if self.switches is None or self.database is None:
            raise NotWired("approvals.kill_switch.release")

        async def find(session):
            return await session.fetch_one(
                "select scope, scope_id from kill_switches where tenant_id = %s and id = %s",
                (ctx.tenant_id, switch_id),
            )

        row = await self.database.transaction(ctx, find)
        if row is None:
            raise PolicyRefused(
                "No such stop switch. لا يوجد مفتاح الإيقاف هذا.",
                policy_id="approvals.kill_switch.not_found",
            )
        await self._require(ctx, "kill_switch.release", KillScope(row["scope"]), row["scope_id"])

        async def work(session):
            await self._line(ctx, "kill_switch.release", switch_id, {
                "scope": row["scope"], "reason": reason})(session)
            return await self.switches.release(ctx, switch_id, reason)

        return await self.database.transaction(ctx, work)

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
        if self.database is None:
            raise NotWired("approvals.kill_switch.status")
        await self._require(ctx, "kill_switch.view", KillScope.TENANT, None)

        async def work(session):
            return await session.fetch_all(
                f"select {_COLUMNS} from kill_switches where tenant_id = %s and engaged "
                "order by engaged_at, id",
                (ctx.tenant_id,),
            )

        return tuple(
            KillSwitch(
                id=row["id"], scope=KillScope(row["scope"]), engaged=row["engaged"],
                reason=row["reason"] or "", engaged_by=row["engaged_by"], at=row["engaged_at"],
                scope_id=row["scope_id"], action=row["action"] or None,
            )
            for row in await self.database.transaction(ctx, work)
        )

    async def _require(self, ctx: Context, permission: str, scope: KillScope, scope_id) -> None:
        """The member's right over what the switch covers, as the database answers it."""
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted(permission)
        workspace = scope_id if scope is KillScope.WORKSPACE else None
        account = scope_id if scope is KillScope.ACCOUNT else None

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_member_may(%s, %s, %s, coalesce(%s::uuid, "
                "kazsocial_account_workspace(%s, %s)), %s, kazsocial_workspace_org_unit(%s, "
                "coalesce(%s::uuid, kazsocial_account_workspace(%s, %s))))",
                (ctx.tenant_id, ctx.actor.id, permission, workspace, ctx.tenant_id, account,
                 account, ctx.tenant_id, workspace, ctx.tenant_id, account),
            )

        if await self.database.transaction(ctx, work) is not True:
            raise NotPermitted(permission)

    def _line(self, ctx: Context, action: str, switch_id, details: dict):
        """One audit line, as work for a transaction."""
        async def work(session):
            await session.execute(
                "select kazsocial_audit_append(%s, 'member', %s, null, %s, 'kill_switch', %s, "
                "%s::jsonb, %s)",
                (ctx.tenant_id, ctx.actor.id, action, str(switch_id), json.dumps(details),
                 ctx.trace_id),
            )

        return work

    async def history(self, ctx: Context, page: PageRequest) -> PageOf[KillSwitch]:
        """Every engagement and release, with who and why."""
        not_wired("approvals.kill_switch.status")
