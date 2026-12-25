"""Parts that do nothing for a suspended organisation, and approvals that wake."""

from __future__ import annotations

from kazsocial.kernel.errors import KillSwitchEngaged
from kazsocial.modules.agent.services.drafting import DraftingService
from kazsocial.modules.storage.ports import tenant_active


class _Suspended:
    """What the send path is told while the organisation is suspended."""

    scope = "suspended"


class _SwitchesWhileActive:
    """The stop switch, with the organisation's status asked first.

    The effect service and the approval cards ask it before anything leaves, so
    a suspension during a run stops the send. A failed read raises, which they
    take as "could not tell". The governor keeps the plain switch: a suspension
    keeps work waiting and refuses nothing for good.
    """

    def __init__(self, switches, database) -> None:
        self._switches = switches
        self._database = database

    async def engaged_for(self, ctx, **asked):
        if not await tenant_active(self._database, ctx):
            return _Suspended()
        return await self._switches.engaged_for(ctx, **asked)


class _DraftsWhileActive(DraftingService):
    """No draft is generated for a suspended organisation.

    The first reply to a person in private carries the consent question, so it
    goes the one send path, approval included. ``ask`` is set when privacy is on.
    """

    def __init__(self, database, models) -> None:
        super().__init__(None, models)  # type: ignore[arg-type]
        self._database = database
        self.ask = None

    def use(self, runtime) -> None:
        """Draft through the checked agent run. Without one the plain path asks a person."""
        self._runtime = runtime

    @property
    def agent(self):
        """The checked agent run, or None when its parts are not there."""
        return self._runtime

    async def draft_reply(self, ctx, request):
        if not await tenant_active(self._database, ctx):
            raise KillSwitchEngaged("suspended")
        output = await super().draft_reply(ctx, request)
        return output if self.ask is None else await self.ask(ctx, request, output)


class _WakingApprovals:
    """The web's approvals: after a decision or an edit the worker is woken, as after a chat."""

    def __init__(self, approvals, wake) -> None:
        self._approvals = approvals
        self._wake = wake

    def __getattr__(self, name: str):
        return getattr(self._approvals, name)

    async def decide(self, ctx, *args, **kwargs):
        found = await self._approvals.decide(ctx, *args, **kwargs)
        self._wake(ctx)
        return found

    async def revise(self, ctx, *args, **kwargs):
        version = await self._approvals.revise(ctx, *args, **kwargs)
        self._wake(ctx)
        return version
