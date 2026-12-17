"""How long a one-time link code stays valid. A profile may set fewer minutes."""

from __future__ import annotations

from dataclasses import dataclass

from kazmax.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the floor on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""


SETTINGS = (
    Setting(
        "place.link.code_minutes",
        Bilingual("Minutes a link code stays valid", "دقائق صلاحية رمز الربط"),
        "At most 30. A profile may set fewer. It cannot set more.",
        maximum=30,
        minimum=1,
    ),
)
