"""Settings this channel owns.

Every maximum here is Discord's own stated number, on the page named in the
notes. A profile may set a lower value, never a higher one. Discord states no
per-route rate limit, so this module declares no rate setting.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the bound on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""
    #: What applies while the organisation has stored nothing.
    default: int | None = None


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "discord.message.max_length",
        Bilingual("Longest message", "أطول رسالة"),
        notes="Discord: a message's content is at most 2000 characters. "
        "https://discord.com/developers/docs/resources/message (read 19 December 2026)",
        maximum=2000,
        default=2000,
    ),
    Setting(
        "discord.custom_id.max_length",
        Bilingual("Longest custom id", "أطول معرّف مخصص"),
        notes="Discord: custom_id is 1-100 characters. "
        "https://discord.com/developers/docs/components/reference (read 19 December 2026)",
        maximum=100,
        default=100,
        minimum=1,
    ),
    Setting(
        "discord.button.label.max_length",
        Bilingual("Longest button label", "أطول عنوان زر"),
        notes="Discord: a button label is at most 80 characters. "
        "https://discord.com/developers/docs/components/reference (read 19 December 2026)",
        maximum=80,
        default=80,
    ),
)
