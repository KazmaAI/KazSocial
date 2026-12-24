"""Settings conversations declares.

``conversations.private_text.max_days`` can only shorten the 30-day cap.
A larger number is beyond that floor.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the floor on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""
    default: int | None = None
    #: A module that requires this one may read it. It can only shorten.
    shared: bool = False


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "conversations.private_text.max_days",
        Bilingual("Days private text is kept", "أيام الاحتفاظ بالنص الخاص"),
        "At most 30 days. A profile may set fewer. It cannot set more.",
        maximum=30,
        default=30,
        shared=True,
    ),
)
