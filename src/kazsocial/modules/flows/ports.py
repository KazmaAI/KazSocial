"""Flows: one loop for every network. A flow is data.

What starts a run is a registered trigger id (``kinds.py``), not a closed list
on the agent. The agent stores that id and does not import this module.

A flow never stores message text. A run stores ids. The same interaction is
answered at most once, across every flow: ``flow_runs`` has a unique index for
that, including an unknown outcome, which is never retried. Retention of the
interaction removes the run. ``flow_answers`` keeps the slot: the account and
a keyed digest of the network post id, never the post id and never any text.
A forget or a deletion of that content removes the slot.

``flows.tag`` needs a consent record and refuses a sensitive trait.
``flows.send_private`` runs only after the person wrote first. Every outward
action needs the governor's permit. Approval ``automatic`` does not skip the
governor.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime, time
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    DraftId,
    InteractionId,
    NetworkPersonId,
)
from kazsocial.modules.governor.ports import (
    ApprovalPolicyId, ApprovalRequestId, CircuitId, DecisionId,
)

FlowId = NewType("FlowId", UUID)
FlowRunId = NewType("FlowRunId", UUID)
FlowAnswerId = NewType("FlowAnswerId", UUID)


class FlowStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


class FlowApproval(StrEnum):
    """Who approves the action. Neither value skips the governor."""

    AUTOMATIC = "automatic"
    POLICY = "policy"


class LimitScope(StrEnum):
    """Whether a condition names one row, or anyone."""

    ANY = "any"
    ONE = "one"


class AskKind(StrEnum):
    """What an interaction asks for, decided when the run starts."""

    QUESTION = "question"  # action flows.answer
    TASK = "task"  # action flows.draft, then approval
    UNKNOWN = "unknown"


class FlowRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    DONE = "done"
    REFUSED = "refused"  # refused before anything was sent
    FAILED = "failed"  # stopped before an outward action
    UNKNOWN = "unknown"  # may have been sent; never retried


@dataclass(frozen=True, slots=True)
class Flow:
    """``flows``: one flow. It names a network only by a registered id."""

    id: FlowId
    name: str
    status: FlowStatus
    trigger_id: str
    action_id: str
    approval: FlowApproval
    network_id: str = ""  # empty: any network
    interaction_kind: str = ""  # empty: any registered interaction kind
    circuit_scope: LimitScope = LimitScope.ANY
    circuit_id: CircuitId | None = None
    person_scope: LimitScope = LimitScope.ANY
    person_id: NetworkPersonId | None = None
    group_ref: str = ""
    subject: str = ""  # a subject-policy name, not a message
    language: str = ""  # empty: any language
    active_from: time | None = None  # empty: any time of day
    active_until: time | None = None
    active_timezone: str = "UTC"  # IANA name; the window is empty when both times are
    approval_policy_id: ApprovalPolicyId | None = None
    stopped: str = ""  # set when a limit is deleted; an active flow cannot carry it
    workspace_scope: LimitScope = LimitScope.ANY
    workspace_id: WorkspaceId | None = None


@dataclass(frozen=True, slots=True)
class FlowRun:
    """``flow_runs``: one pass of one flow. Ids only, never message text."""

    id: FlowRunId
    flow_id: FlowId | None
    action_id: str
    status: FlowRunStatus
    ask_kind: AskKind
    interaction_id: InteractionId | None = None
    account_id: ConnectedAccountId | None = None
    person_id: NetworkPersonId | None = None
    draft_id: DraftId | None = None
    decision_id: DecisionId | None = None
    answer_id: FlowAnswerId | None = None  # set while a reply holds the slot


@dataclass(frozen=True, slots=True)
class ApprovalPending:
    """Nothing was sent. The run waits for a person to approve it.

    A send method returns this instead of an ``EffectResult``. It has no
    ``outcome``, so it cannot be read as sent, refused or unknown. When the
    approval arrives the worker sends, and the run holds the outcome.
    """

    run_id: FlowRunId


@dataclass(frozen=True, slots=True)
class DeletionPending:
    """Nothing was deleted. A person must approve this request first."""

    request_id: ApprovalRequestId


@dataclass(frozen=True, slots=True)
class FlowAnswer:
    """``flow_answers``: the answer slot that survives retention of the interaction."""

    id: FlowAnswerId
    account_id: ConnectedAccountId
    post_key: str  # keyed digest of the network post id; never the id, never text


class FlowStorePort(Port):
    """Flows, runs and the answer slot.

    A reply (``flows.answer`` or ``flows.send_private``) claims ``flow_answers``
    and its journal row in one database function, before the send. The run is
    recorded after. Refused and failed release the slot. Unknown keeps it.
    The database rejects a reply run that does not hold a slot.
    The run, its interaction and its slot name one account.
    """

    @abstractmethod
    async def finish_waiting(
        self, ctx: Context, run_id: FlowRunId, decision_id, status: FlowRunStatus,
    ) -> None:
        """Finish a run that waited for a person, with the decision that ended the wait."""

    @abstractmethod
    async def create_flow(self, ctx: Context, flow: Flow) -> FlowId:
        """Store a flow."""

    @abstractmethod
    async def get_flow(self, ctx: Context, flow_id: FlowId) -> Flow | None:
        """One flow."""

    @abstractmethod
    async def list_flows(self, ctx: Context, *, status: FlowStatus | None = None) -> list[Flow]:
        """The tenant's flows."""

    @abstractmethod
    async def update_flow(self, ctx: Context, flow: Flow) -> None:
        """Change a stored flow. Refused when it is not stored."""

    @abstractmethod
    async def set_status(self, ctx: Context, flow_id: FlowId, status: FlowStatus) -> None:
        """Pause, resume or archive a flow."""

    @abstractmethod
    async def start_run(self, ctx: Context, run: FlowRun) -> FlowRunId:
        """Record a run that is not a reply. A reply uses :meth:`start_reply`."""

    @abstractmethod
    async def start_reply(
        self, ctx: Context, run: FlowRun, answer: FlowAnswer,
        policy_id: ApprovalPolicyId | None = None, asked_by: UUID | None = None,
    ) -> FlowRunId:
        """Claim the slot and insert the reply run, in one transaction.

        A run that waits for approval ends the quiet-hours hold of its
        interaction. *asked_by* is the member who asked for the send: the
        governor judges a closed circuit by it when the worker resumes.
        """

    @abstractmethod
    async def release_answer(
        self, ctx: Context, account_id: ConnectedAccountId, post_key: str,
        effect_id: UUID | None = None, waiting_run_id: UUID | None = None,
    ) -> None:
        """Drop the slot of a refused or failed reply. The run stays.

        Only the delivery that owns the slot may release it, and it names that
        ownership: the journal row it claimed (*effect_id*) or the waiting run
        that claimed the slot (*waiting_run_id*). No owner releases nothing.
        The named journal row must be settled (refused, failed or absent). A
        done, unknown or still-running send keeps its slot. The database
        raises if one still holds it.
        """

    @abstractmethod
    async def forget_answer(self, ctx: Context, post_key: str) -> int:
        """Remove the slot and its reply run. Either may be deleted first."""

    @abstractmethod
    async def set_waiting_request(
        self, ctx: Context, run_id: FlowRunId, request_id: UUID | None,
        policy_id: ApprovalPolicyId | None,
    ) -> None:
        """Name the exact approval request a waiting run waits for, and its policy."""

    @abstractmethod
    async def mark_cards_sent(self, ctx: Context, run_id: FlowRunId, *, note: str = "") -> None:
        """Record that every card of this waiting run is settled. A retry sends none again.

        *note* is kept on the run for an administrator when a card was refused
        by the chat app itself; an empty note clears the earlier one.
        """

    @abstractmethod
    async def waiting_runs_without_cards(
        self, ctx: Context, *, now: datetime | None = None, limit: int = 50
    ) -> list[FlowRun]:
        """Waiting runs whose cards are not all sent and whose next attempt is due."""

    async def send_time(self, ctx: Context, run_id: FlowRunId) -> tuple:
        """``(send_at, send_reached_at)``. A store that keeps no times has none."""
        return (None, None)

    async def mark_due(self, ctx: Context, run_id: FlowRunId) -> None:
        """Note that the run's time was reached."""

    async def change_send_time(self, ctx: Context, run_id: FlowRunId, at: datetime) -> bool:
        """A new time, or False when the run's time has begun or it no longer waits."""
        return False

    async def waiting_of_draft(self, ctx: Context, draft_id: DraftId) -> FlowRunId | None:
        """The run that waits for approval of this draft."""
        return None

    @abstractmethod
    async def held_since(
        self, ctx: Context, interaction_id: InteractionId, until: datetime | None = None,
    ) -> datetime | None:
        """Since when quiet hours have held this reply.

        With *until*, note that they hold it until then. A hold keeps its first
        time until a reply run of the interaction ends, or one begins to wait
        for approval (:meth:`start_reply`). Without *until*, only read: None
        when no hold is open.
        """

    @abstractmethod
    async def next_card_attempt_at(self, ctx: Context) -> datetime | None:
        """When the earliest unsent card is due, or None. A run with no stored time is due now."""

    @abstractmethod
    async def record_card_fault(
        self, ctx: Context, run_id: FlowRunId, *, attempts: int,
        next_attempt_at: datetime, error: str,
    ) -> None:
        """Store a card fault on the run: the attempts and when to try again."""

    @abstractmethod
    async def get_run(self, ctx: Context, run_id: FlowRunId) -> FlowRun | None:
        """One run."""

    async def unsettled(self, ctx: Context, effect_ids: list) -> dict:
        """For each of these sends the network was asked about: how often, when the
        asking ended, and the draft that was sent."""
        not_wired("flows.store.unsettled")

    @abstractmethod
    async def runs_for_interaction(self, ctx: Context, interaction_id: InteractionId) -> list[FlowRun]:
        """Every run that names this interaction, across every flow."""
