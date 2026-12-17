"""The one door for every outward action: stop switch, journal, act, record.

1. ``StopSwitchPort.engaged_for`` (the governor's one answer) is asked first; an engaged switch, or an
   error while asking, refuses before anything is done.
2. The intent is committed to the effect journal with its idempotency key; the same key returns the
   earlier record instead of acting twice.
3. The action runs and its :class:`~kazmax.kernel.effects.EffectResult` is recorded.
4. An ``unknown`` outcome is never retried. The reconciler asks the other side; when it still cannot
   tell, a person decides.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Protocol
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.ids import WorkspaceId
from kazmax.modules.effects.ports import (
    EffectId, EffectIntent, EffectJournalPort, EffectRecord, Reconciliation,
)

logger = logging.getLogger(__name__)


class _StopSwitch(Protocol):
    """What the service asks first. The governor's ``KillSwitchPort`` satisfies this.

    It is not a port of this module. The stop switch belongs to the governor,
    and effects does not import a higher layer.
    """

    async def engaged_for(
        self, ctx: Context, *, workspace_id: WorkspaceId | None, account_id: UUID | None,
        action: str, autonomous: bool,
    ) -> object | None:
        """The switch that stops this action, if any."""


class _Outbox(Protocol):
    """Events written with the action. The events ``OutboxPort`` satisfies this.

    Events already requires effects, so this module does not import it.
    """

    async def append(self, ctx: Context, session: object, event: object) -> object:
        """Write one event inside the caller's transaction."""

#: The action itself: it receives the journal record and returns what happened.
Action = Callable[[EffectRecord], Awaitable[EffectResult]]
#: A check at the other side for an unknown outcome (did the action land?).
Checker = Callable[[EffectRecord], Awaitable[Reconciliation]]


class EffectService:
    """Runs outward actions through the stop switch and the effect journal."""

    def __init__(
        self, journal: EffectJournalPort, kill_switches: _StopSwitch, outbox: _Outbox,
    ) -> None:
        self._journal = journal
        self._kill_switches = kill_switches
        self._outbox = outbox

    async def perform(
        self, ctx: Context, intent: EffectIntent, action: Action, *, autonomous: bool
    ) -> EffectResult:
        """Check the stop switch, journal the intent, run *action*, record its outcome.

        Refused (``KillSwitchEngaged``) before anything is done when a switch is on for the
        workspace, the connected account, the kind of action, or autonomous actions.
        """
        not_wired("effects.perform")

    async def dispatch_pending(self, ctx: Context, actions: dict[str, Action], *, limit: int = 100) -> int:
        """Run deferred intents whose transaction committed (the effect outbox)."""
        not_wired("effects.outbox")

    async def reconcile_unknown(self, ctx: Context, checkers: dict[str, Checker], *, limit: int = 100) -> int:
        """Ask the other side about unknown outcomes; what still cannot be told goes to a person."""
        not_wired("effects.reconcile")

    async def resolve_by_person(
        self, ctx: Context, effect_id: EffectId, *, happened: bool, note: str
    ) -> EffectRecord:
        """A person settles an unknown outcome; the decision is audited."""
        not_wired("effects.resolve_by_person")
