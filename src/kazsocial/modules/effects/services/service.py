"""The one door for every outward action: stop switch, journal, act, record.

1. ``StopSwitchPort.engaged_for`` (the governor's one answer) is asked first; an engaged switch, or an
   error while asking, refuses before anything is done.
2. The intent is committed to the effect journal with its idempotency key. Only the call that
   inserts the row runs the action. The same key returns the earlier record.
3. The action runs and its :class:`~kazsocial.kernel.effects.EffectResult` is recorded.
4. An ``unknown`` outcome is never retried. The reconciler asks the other side; when it still cannot
   tell, a person decides.
"""

from __future__ import annotations

import asyncio
import logging
import traceback
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.effects import IN_FLIGHT_S, EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, DeliveryNotStarted, KillSwitchEngaged, NotPermitted, NotRecorded, PolicyRefused,
    RefusedBeforeEffect, not_wired,
)
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.modules.effects.permit import needs_permit
from kazsocial.modules.effects.ports import (
    IN_FLIGHT_EFFECT, OPEN_TRANSACTION_EFFECT, STALE_EFFECT, EffectId, EffectIntent,
    EffectJournalPort, EffectRecord, EffectStatus, JournalClaim, Reconciliation,
    delivery_is_stale, journal_reconciliation,
)

logger = logging.getLogger(__name__)

#: How often a running action renews its lease. Well inside the lease itself.
LEASE_RENEW_S = IN_FLIGHT_S / 4


def _account_of(target: str):
    """The connected account, when *target* is its id. A bad target is no account."""
    from uuid import UUID

    try:
        return UUID(target)
    except ValueError:
        return None


def _bound_permit(ctx: Context, intent: EffectIntent, permit: Permit | None) -> bool:
    """True when *permit* names this organisation and this exact intent.

    The binding is compared field by field, never parsed out of the
    idempotency key. A kind that carries a draft needs the permit to name the
    same interaction, draft, version and content digest, and the network must
    match too. An empty digest on either side is not a match.
    """
    if permit is None:
        return False
    if str(permit.tenant_id) != str(ctx.tenant_id):
        return False
    if permit.action != intent.kind or permit.account != str(intent.target):
        return False
    if permit.network != intent.network:
        return False
    if not intent.request_digest or permit.content_digest != intent.request_digest:
        return False
    now = datetime.now(timezone.utc)
    if not (permit.issued_at <= now < permit.expires_at):
        return False
    if intent.interaction_id is not None:
        if permit.interaction_id != str(intent.interaction_id):
            return False
    elif permit.interaction_id:
        return False
    if intent.draft_id is not None:
        if permit.draft_id != str(intent.draft_id):
            return False
        if permit.draft_version != intent.draft_version:
            return False
    elif permit.draft_id:
        return False
    if intent.draft_version and permit.draft_version != intent.draft_version:
        return False
    return True


def _result_of(record: EffectRecord) -> EffectResult:
    """The outcome already stored. Unknown stays unknown and is not run again."""
    if record.status in (EffectStatus.DONE, EffectStatus.RECONCILED_DONE):
        outcome = Outcome.DONE
    elif record.status in (EffectStatus.REFUSED, EffectStatus.RECONCILED_ABSENT, EffectStatus.ABANDONED):
        outcome = Outcome.REFUSED
    else:
        outcome = Outcome.UNKNOWN
    return EffectResult(outcome, record.id, record.external_id, record.detail)


def _unchosen(claim: JournalClaim) -> EffectResult:
    """A row this call did not insert. Do not run it."""
    record = claim.record
    if record is None:
        return EffectResult(Outcome.UNKNOWN, new_id(), detail=IN_FLIGHT_EFFECT)
    if record.status in (EffectStatus.PENDING, EffectStatus.RUNNING):
        detail = STALE_EFFECT if delivery_is_stale(record) else IN_FLIGHT_EFFECT
        return EffectResult(Outcome.UNKNOWN, record.id, detail=detail)
    return _result_of(record)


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
        self, ctx: Context, intent: EffectIntent, action: Action, *, autonomous: bool,
        slot=None, permit: Permit | None = None, retry_refused: bool = False,
    ) -> EffectResult:
        """Check the stop switch, claim the journal, run *action*, record its outcome.

        Refused (``KillSwitchEngaged``) before anything is done when a switch is on for the
        workspace, the connected account, the kind of action, or autonomous actions.
        A kind that needs a permit runs only with one bound to this intent: the same
        organisation, action, account, draft version and content digest. This is
        enforced here, whoever the caller is.
        Only the call that inserts the journal row runs *action*. A stored outcome is
        returned as it was recorded. A pending or running row this call did not insert
        is not run. An old one asks for reconciliation first.
        With *retry_refused*, a stored refusal that never reached the network (or a
        reconciled-absent row) is claimed once more; a refusal the network answered is
        not, because it has a finish time. Unknown, running and done are never retried.
        """
        account = _account_of(intent.target)
        if await self._journal.in_transaction():
            raise ConfigError(OPEN_TRANSACTION_EFFECT)
        try:
            switch = await self._kill_switches.engaged_for(
                ctx, workspace_id=intent.workspace_id, account_id=account, action=intent.kind,
                autonomous=autonomous,
            )
        except Exception as exc:
            raise KillSwitchEngaged("unknown") from exc
        if switch is not None:
            raise KillSwitchEngaged(str(getattr(switch, "scope", "tenant")))
        if needs_permit(intent.kind) and not _bound_permit(ctx, intent, permit):
            raise PolicyRefused(
                "This action needs a permit for this exact request. "
                "هذا الإجراء يحتاج تصريحا لهذا الطلب نفسه.",
                policy_id="effects.permit",
            )
        claim = await self._journal.begin(ctx, intent, slot)
        if not claim.claimed:
            if not retry_refused or claim.record is None:
                return _unchosen(claim)
            retried = await self._journal.reclaim(
                ctx, claim.record.id,
                reason="Retried after a refusal that never reached the network.",
            )
            if not retried.claimed:
                return _unchosen(claim)
            claim = retried
        record = claim.record
        lease = asyncio.create_task(self._hold_lease(ctx, record))
        try:
            try:
                result = await action(record)
            finally:
                lease.cancel()
                await asyncio.gather(lease, return_exceptions=True)
        except (RefusedBeforeEffect, DeliveryNotStarted) as exc:
            detail = exc.safe_message
            await self._journal.refuse(ctx, record.id, detail=detail)
            return EffectResult(Outcome.REFUSED, record.id, detail=detail)
        except NotRecorded:
            raise
        except Exception as exc:
            # The type and the place only: a message may hold words or a secret.
            at = traceback.extract_tb(exc.__traceback__)[-1]
            logger.warning(
                "%s ended without an answer: %s at %s:%s",
                intent.kind, type(exc).__name__, Path(at.filename).name, at.lineno)
            result = EffectResult(
                Outcome.UNKNOWN, record.id, detail="The outcome is unknown. النتيجة غير معروفة.",
            )
        if result.effect_id != record.id:
            result = EffectResult(result.outcome, record.id, result.external_id, result.detail)
        finished = await self._journal.finish(ctx, record.id, result)
        return _result_of(finished)

    async def renew(self, ctx: Context, record: EffectRecord) -> bool:
        """Renew this attempt's lease. False when the attempt no longer holds it."""
        return await self._journal.renew(ctx, record.id, attempt=record.attempt)

    async def _hold_lease(self, ctx: Context, record: EffectRecord) -> None:
        """Keep a live action from being taken for an abandoned one."""
        while True:
            await asyncio.sleep(LEASE_RENEW_S)
            try:
                if not await self.renew(ctx, record):
                    return
            except Exception as exc:  # the next turn tries again
                logger.warning("A delivery lease was not renewed: %s", type(exc).__name__)

    async def dispatch_pending(self, ctx: Context, actions: dict[str, Action], *, limit: int = 100) -> int:
        """Run deferred intents whose transaction committed (the effect outbox)."""
        not_wired("effects.outbox")

    async def get(self, ctx: Context, effect_id: EffectId) -> EffectRecord | None:
        """One stored effect."""
        return await self._journal.get(ctx, effect_id)

    async def record_reconciliation(
        self, ctx: Context, effect_id: EffectId, result: EffectResult, *,
        checked_by: str, account_id,
    ) -> EffectRecord:
        """Write one network check through :func:`journal_reconciliation`. Not a retry.

        The result must name this effect, and the account must be the effect's
        stored target. A finished effect is returned as stored.
        """
        if result.effect_id != effect_id:
            raise PolicyRefused(
                "The check names another effect. الفحص يسمي إجراء آخر.",
                policy_id="effects.reconcile",
            )
        stored = await self._journal.get(ctx, effect_id)
        if stored is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        if str(stored.target) != str(account_id):
            raise PolicyRefused(
                "This effect belongs to another account. هذا الإجراء يخص حسابا آخر.",
                policy_id="effects.reconcile",
            )
        if stored.status not in (
            EffectStatus.PENDING, EffectStatus.RUNNING, EffectStatus.UNKNOWN,
        ):
            return stored
        if (
            stored.status in (EffectStatus.PENDING, EffectStatus.RUNNING)
            and not delivery_is_stale(stored)
        ):
            raise PolicyRefused(
                "This effect is still running. Do not reconcile it yet. "
                "هذا الإجراء ما زال يعمل. لا تصالحه بعد.",
                policy_id="effects.reconcile",
            )
        return await self._journal.reconcile(
            ctx, effect_id, journal_reconciliation(result, checked_by=checked_by),
        )

    async def reconcile_unknown(self, ctx: Context, checkers: dict[str, Checker], *, limit: int = 100) -> int:
        """Ask the other side about unknown outcomes; what still cannot be told goes to a person."""
        rows = await self._journal.list_unknown(ctx, limit=limit)
        done = 0
        for record in rows:
            checker = checkers.get(record.kind)
            if checker is None:
                continue
            finding = await checker(record)
            await self._journal.reconcile(ctx, record.id, finding)
            done += 1
        return done

    async def resolve_by_person(
        self, ctx: Context, effect_id: EffectId, *, happened: bool, note: str
    ) -> EffectRecord:
        """A person settles an unknown outcome; the decision is audited. Never sends.

        The actor is a member who holds ``effect.resolve``. The effect is
        unknown and the asking about it has ended. The effect, publication, run
        and approval change together. Of two people at once, one records and
        the other is refused.
        """
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("effect.resolve")
        return await self._journal.resolve_by_person(
            ctx, effect_id, happened=happened, note=note,
        )
