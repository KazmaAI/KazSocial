"""The floors of a flow. Pure checks. The service calls them when it is wired.

An unknown run status may not start another answer. Approval ``automatic``
does not count as the governor's permission.
"""

from __future__ import annotations

from kazsocial.modules.flows.ports import FlowRunStatus

#: Actions that reply to the person. Only these take the one-answer slot.
REPLY_ACTIONS: frozenset[str] = frozenset({"flows.answer", "flows.send_private"})

#: Statuses that already hold the interaction. A new answer cannot start.
HELD: frozenset[FlowRunStatus] = frozenset({
    FlowRunStatus.QUEUED,
    FlowRunStatus.RUNNING,
    FlowRunStatus.WAITING_FOR_APPROVAL,
    FlowRunStatus.DONE,
    FlowRunStatus.UNKNOWN,
})


def tag_is_allowed(*, has_consent: bool, trait: str | None) -> bool:
    """A tag needs a consent record and is never a sensitive trait."""
    return has_consent and trait is None


def private_send_is_allowed(*, person_wrote_first: bool) -> bool:
    """A private message goes out only after the person wrote first."""
    return person_wrote_first


def outward_is_allowed(*, governor_allows: bool, has_permit: bool, approval_automatic: bool) -> bool:
    """Every outward action needs the governor's permit. Automatic approval changes nothing."""
    del approval_automatic
    return governor_allows and has_permit


def holds_answer_slot(action_id: str, status: FlowRunStatus) -> bool:
    """Whether this run is the reply to the person. A draft, tag, handoff or notice is not."""
    return action_id in REPLY_ACTIONS and status in HELD


def may_start_answer(status: FlowRunStatus | None, action_id: str = "flows.answer") -> bool:
    """Whether a new reply may start. None means no earlier run. Unknown is never retried."""
    if action_id not in REPLY_ACTIONS:
        return True
    return status not in HELD
