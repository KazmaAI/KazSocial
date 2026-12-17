"""Settings this network owns. A profile may set a lower maximum. Not a higher one."""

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
        "place.reply.max_chars",
        Bilingual("Maximum characters in a reply", "الحد الأقصى لأحرف الرد"),
        "Sample shape only: at most 500 here. Delete this setting when the platform states no maximum.",
        maximum=500,
        minimum=1,
        floor="place.floor.one_rule",
    ),
)
