"""Settings this channel owns.

Add a Setting only when the platform's own documentation states a maximum.
Do not invent a number. A profile may then set a lower value, not a higher one.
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


SETTINGS: tuple[Setting, ...] = ()
