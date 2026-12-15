"""The floors of a flow. Pure checks. The service calls them when it is wired.

An unknown run status may not start another answer. Approval ``automatic``
does not count as the governor's permission.
"""

from __future__ import annotations

from kazmax.modules.flows.ports import FlowRunStatus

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


def may_start_answer(status: FlowRunStatus | None) -> bool:
    """Whether a new answer may start. None means no earlier run. Unknown is never retried."""
    return status not in HELD
