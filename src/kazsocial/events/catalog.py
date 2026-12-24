"""The event registry.

Each module declares the event types it writes in its ``events.py``. This
module reads that registry. It is not a closed list: a new module adds an
event by declaring it, and does not edit this file.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import RegistryKind, registries_at_start


def _load() -> dict[str, B]:
    registries = registries_at_start()
    found = {
        entry.id: entry.value.title  # type: ignore[attr-defined]
        for entry in registries.entries
        if entry.kind is RegistryKind.EVENTS
    }
    return dict(sorted(found.items()))


#: Every event type the installed modules declare, keyed by id.
EVENT_TYPES: dict[str, B] = _load()


def is_known(event_type: str) -> bool:
    """Whether *event_type* is declared by an installed module."""
    return event_type in EVENT_TYPES
