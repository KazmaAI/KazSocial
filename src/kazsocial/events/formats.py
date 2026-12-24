"""Wire formats of domain events: the KazSocial envelope and CloudEvents 1.0.

Webhooks and outside buses carry one of these. The payload is masked by key and by value before it
leaves, and outside text in it (posts, messages) stays marked as data.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from kazsocial.kernel.errors import not_wired

#: The version of the KazSocial envelope.
ENVELOPE_VERSION = "1"
#: ``source`` of every CloudEvent: the install's public URL is appended.
CLOUDEVENTS_SOURCE_PREFIX = "kazsocial:"


class EventLike(Protocol):
    """What a formatter reads from an event (``kazsocial.modules.events.ports.DomainEvent`` has it)."""

    @property
    def type(self) -> str: ...

    @property
    def occurred_at(self) -> datetime: ...

    @property
    def payload(self) -> Mapping[str, object]: ...


def to_envelope(event: EventLike, *, delivery_id: str | None = None) -> dict[str, object]:
    """``{"version", "id", "type", "occurred_at", "tenant_id", "workspace_id", "data"}``."""
    not_wired("events.format.envelope")


def to_cloudevent(event: EventLike, *, source: str) -> dict[str, object]:
    """A CloudEvents 1.0 structured-mode JSON object (``specversion``, ``id``, ``source``, ``type``...)."""
    not_wired("events.format.cloudevents")
