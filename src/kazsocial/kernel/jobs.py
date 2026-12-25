"""A periodic job a module declares.

A module that needs one puts ``JOBS`` in its own ``jobs.py``; the runtime finds
it there, so a new job is no edit of the core. A step is one bounded piece of
work for one organisation.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field


@dataclass
class JobRun:
    """What one step is given: the built parts by name, and where it left off."""

    parts: Mapping[str, object] = field(default_factory=dict)
    #: Kept between the steps of one job and organisation.
    bookmark: str = ""


@dataclass(frozen=True, slots=True)
class Job:
    name: str
    every_s: int
    #: A step whose part is not built does nothing.
    step: Callable[[object, JobRun], Awaitable[object]]
    #: The option that must be on for the organisation, or "" for none.
    option_id: str = ""
