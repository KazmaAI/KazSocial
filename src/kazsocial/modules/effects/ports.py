"""Effects: the journal of outward actions, idempotency keys and the stop-all switch.

Every action that changes something outside KazSocial (a post, a reply, a
message, a webhook) is recorded before it runs and after it returns
(docs/06-architecture.md, rules 3 and 4):

1. the stop-all switch is checked (the governor's ``KillSwitchPort.engaged_for``,
   the one answer; the service takes that port and does not import the governor);
2. an intent is written with its idempotency key (:meth:`EffectJournalPort.begin`);
3. the action runs;
4. its :class:`~kazsocial.kernel.effects.EffectResult` is recorded (done, refused or unknown).

An ``unknown`` outcome is never retried blindly. It is reconciled by asking
the other side, or shown to a person (docs/03-lessons.md, lesson 3).
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.kernel.base import Port, tenantless

EffectId = NewType("EffectId", UUID)

#: Returned when a pending or running row is old enough to treat the worker as gone.
STALE_EFFECT = (
    "Reconcile this effect before another send. صالح هذا الإجراء قبل إرسال آخر."
)
#: Returned when another live delivery already holds the journal row.
IN_FLIGHT_EFFECT = (
    "Another delivery holds this effect. تسليم آخر يمسك هذا الإجراء."
)


#: Returned when an outward action would be recorded inside the caller's own transaction.
OPEN_TRANSACTION_EFFECT = (
    "A send is recorded before it runs, so it cannot run inside the caller's "
    "transaction: a savepoint there could be rolled back after the message left. "
    "الإرسال يُسجَّل قبل تنفيذه، فلا يعمل داخل معاملة المستدعي: "
    "يمكن أن تُلغى نقطة الحفظ هناك بعد خروج الرسالة."
)


class EffectStatus(StrEnum):
    PENDING = "pending"  # recorded, not started (the effect outbox)
    RUNNING = "running"
    DONE = "done"
    REFUSED = "refused"  # refused before anything was done
    UNKNOWN = "unknown"  # may or may not have happened
    RECONCILED_DONE = "reconciled_done"  # checked at the other side: it happened
    RECONCILED_ABSENT = "reconciled_absent"  # checked at the other side: it did not
    ABANDONED = "abandoned"  # a person decided to let it go



class ReserveState(StrEnum):
    NEW = "new"  # the caller runs the request
    IN_PROGRESS = "in_progress"  # another request with the key is running: answer 409
    REPLAY = "replay"  # done before: return the stored response
    MISMATCH = "mismatch"  # the key was used with a different request: refuse


@dataclass(frozen=True, slots=True)
class EffectIntent:
    #: A stable kind such as ``x.post``, ``x.reply``, ``x.dm``, ``channel.send``, ``webhook.deliver``.
    kind: str
    #: What it acts on (an X account, a chat, an endpoint), never a secret.
    target: str
    idempotency_key: str
    #: A hash of the request, to tell a replay from a different request with the same key.
    request_digest: str
    #: A safe one-line summary for people.
    summary: str = ""
    workspace_id: WorkspaceId | None = None
    #: Record now, run after commit (the effect outbox).
    deferred: bool = False
    #: The binding a permit must name. A kind that carries a draft sets all of them.
    network: str = ""
    interaction_id: UUID | None = None
    draft_id: UUID | None = None
    draft_version: int = 0


@dataclass(frozen=True, slots=True)
class EffectRecord:
    """``effect_journal``: one outward action, as recorded before and after it ran."""

    id: EffectId
    kind: str
    target: str
    status: EffectStatus
    idempotency_key: str
    attempt: int
    created_at: datetime
    finished_at: datetime | None = None
    external_id: str | None = None
    detail: str = ""
    #: When the current attempt started, or last renewed its lease.
    started_at: datetime | None = None


def delivery_is_stale(record: EffectRecord, *, now: datetime | None = None) -> bool:
    """True when the current attempt's lease is over, so its worker is gone.

    It lives here, beside the record it reads, so every module that holds an
    effect can ask without importing another module's services.
    """
    from kazsocial.kernel.effects import IN_FLIGHT_S

    started = record.started_at or record.created_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    clock = now or datetime.now(timezone.utc)
    return (clock - started).total_seconds() >= IN_FLIGHT_S


def refusal_is_retryable(record: EffectRecord) -> bool:
    """True when a stored refusal provably never reached the network.

    That is the rule :meth:`EffectJournalPort.reclaim` claims by: a refusal
    with no finish time, or a reconciled-absent row. A refusal the network
    answered has a finish time and is never retried.
    """
    return record.status is EffectStatus.RECONCILED_ABSENT or (
        record.status is EffectStatus.REFUSED and record.finished_at is None
    )


@dataclass(frozen=True, slots=True)
class JournalClaim:
    """Whether this call inserted the journal row and may run the action."""

    record: EffectRecord | None
    claimed: bool


@dataclass(frozen=True, slots=True)
class Reconciliation:
    """What a check at the other side found for an unknown outcome."""

    #: ``True`` it happened, ``False`` it did not, ``None`` still cannot tell.
    happened: bool | None
    checked_by: str
    external_id: str | None = None
    detail: str = ""


def journal_reconciliation(result: EffectResult, *, checked_by: str) -> Reconciliation:
    """Map a network ``reconcile`` result onto this journal.

    ``DONE`` happened. ``REFUSED`` did not. ``UNKNOWN`` still cannot tell, and
    it is not a reason to send again. This is the only mapping. ``perform``
    does not call it: an unknown send stays unknown until a later check.
    """
    if result.outcome is Outcome.DONE:
        happened: bool | None = True
    elif result.outcome is Outcome.REFUSED:
        happened = False
    else:
        happened = None
    return Reconciliation(
        happened=happened, checked_by=checked_by,
        external_id=result.external_id, detail=result.detail,
    )


@dataclass(frozen=True, slots=True)
class StoredResponse:
    status_code: int
    body: bytes
    content_type: str = "application/json"


@dataclass(frozen=True, slots=True)
class Reservation:
    state: ReserveState
    response: StoredResponse | None = None




class EffectJournalPort(Port):
    """The record of every outward action."""

    async def in_transaction(self) -> bool:
        """True when the caller already holds a transaction on this journal's database.

        The record of a send must be durable before the send. Inside the
        caller's transaction it is only a savepoint, which can be rolled back
        after the message has left, so :meth:`begin`, :meth:`finish`,
        :meth:`refuse` and :meth:`reclaim` refuse there.
        """
        return False

    @abstractmethod
    async def begin(self, ctx: Context, intent: EffectIntent, slot=None) -> JournalClaim:
        """Insert the intent as ``running``, or return the row this call did not claim.

        Only the call that inserts the row may run the action. The same key
        returns the stored row with ``claimed`` false. *slot*, when given, runs
        in that same transaction before the insert commits.
        """

    @abstractmethod
    async def finish(self, ctx: Context, effect_id: EffectId, result: EffectResult) -> EffectRecord:
        """Record the outcome the action returned.

        A done or unknown outcome also replaces an absent answer given while
        the action still ran: what may have left is never recorded as absent.
        """

    async def renew(self, ctx: Context, effect_id: EffectId, *, attempt: int) -> bool:
        """Renew the lease of a running attempt. False when it is no longer held."""
        return True

    @abstractmethod
    async def refuse(self, ctx: Context, effect_id: EffectId, *, detail: str) -> EffectRecord:
        """Record a refusal that never reached the network.

        The row keeps no finish time, so one later attempt may reclaim it. A
        refusal the network answered goes through :meth:`finish` instead.
        """

    @abstractmethod
    async def reclaim(self, ctx: Context, effect_id: EffectId, *, reason: str) -> JournalClaim:
        """Claim one more attempt of an effect that provably did not happen.

        One atomic update: only a ``refused`` row with no finish time, or a
        ``reconciled_absent`` row, is claimed, so exactly one caller wins. An
        unknown, running, pending or done row is never claimed. The attempt
        count rises and the earlier detail is kept.
        """

    @abstractmethod
    async def get(self, ctx: Context, effect_id: EffectId) -> EffectRecord | None:
        """One record."""

    @abstractmethod
    async def find(self, ctx: Context, idempotency_key: str) -> EffectRecord | None:
        """The record with this key."""

    @abstractmethod
    async def list_unknown(
        self, ctx: Context, *, older_than_s: float = 0.0, limit: int = 100
    ) -> list[EffectRecord]:
        """Unknown outcomes waiting for a check."""

    @abstractmethod
    async def list_pending(self, ctx: Context, *, limit: int = 100) -> list[EffectRecord]:
        """Deferred intents waiting to run after their transaction committed."""

    @abstractmethod
    async def reconcile(self, ctx: Context, effect_id: EffectId, finding: Reconciliation) -> EffectRecord:
        """Record what a check at the other side found."""

    async def resolve_by_person(
        self, ctx: Context, effect_id: EffectId, *, happened: bool, note: str
    ) -> EffectRecord:
        """Record what the member in *ctx* found about an unknown send, and audit it."""
        not_wired("effects.resolve_by_person")

    @abstractmethod
    async def abandon(self, ctx: Context, effect_id: EffectId, *, reason: str) -> EffectRecord:
        """A person decided an unknown outcome needs nothing more."""

    @tenantless
    @abstractmethod
    async def tenants_with_unknown(self) -> list[TenantId]:
        """Tenants with unknown outcomes, for the reconciler's sweep."""


class IdempotencyStorePort(Port):
    """Idempotency keys of API requests (``Idempotency-Key``) and other repeatable calls."""

    @abstractmethod
    async def reserve(
        self, ctx: Context, scope: str, key: str, request_digest: str, *, ttl_s: float = 86_400.0
    ) -> Reservation:
        """Claim *key*, or say it is running, done before, or used for another request."""

    @abstractmethod
    async def complete(self, ctx: Context, scope: str, key: str, response: StoredResponse) -> None:
        """Store the response to replay."""

    @abstractmethod
    async def release(self, ctx: Context, scope: str, key: str) -> None:
        """Free *key* after a failure that did nothing, so the caller may try again."""

    @abstractmethod
    async def purge_expired(self, ctx: Context) -> int:
        """Delete expired keys."""
