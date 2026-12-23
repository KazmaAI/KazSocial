"""Settings this network owns."""

from __future__ import annotations

from dataclasses import dataclass

from kazmax.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the limits on its value."""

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
        "telegram.contact.email",
        Bilingual("Monitored contact address", "عنوان التواصل المراقب"),
        "Plain text the organisation types. No maximum. Validated as an email.",
        value_type="email",
    ),
    Setting(
        "telegram.reply.max_chars",
        Bilingual("Longest reply", "أطول رد"),
        "sendMessage text: 1-4096 characters, https://core.telegram.org/bots/api#sendmessage, "
        "read 23 December 2026.",
        maximum=4096,
        minimum=1,
        default=4096,
    ),
)
