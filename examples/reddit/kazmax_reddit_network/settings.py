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
    value_type: str = ""
    choices: tuple[str, ...] = ()
    #: What applies while the organisation has stored nothing.
    default: int | None = None


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "reddit.contact.email",
        Bilingual("Monitored contact address", "عنوان التواصل المراقب"),
        "Plain text the organisation types. No maximum. Validated as an email.",
        value_type="email",
    ),
    Setting(
        "reddit.reply.max_chars",
        Bilingual("Longest reply", "أطول رد"),
        "Characters in one comment, the added disclosure included. 10000 is recalled from "
        "memory: Reddit's API page refused on 23 December 2026. Confirm it.",
        maximum=10000,
        minimum=1,
        default=10000,
    ),
)
