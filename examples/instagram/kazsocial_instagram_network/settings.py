"""Settings this network owns. A number is declared only where Meta states one."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the bounds of its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""
    value_type: str = ""
    choices: tuple[str, ...] = ()
    default: int | None = None


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "igdm.message.max_bytes",
        Bilingual("Longest private message in bytes", "أطول رسالة خاصة بالبايت"),
        "Meta's Send API page: text must be UTF-8 and 1000 bytes or less. Read 24 December 2026.",
        maximum=1000,
        minimum=1,
        default=1000,
    ),
)
