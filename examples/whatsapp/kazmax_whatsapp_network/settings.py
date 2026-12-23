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
    default: int | None = None


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "wacloud.contact.email",
        Bilingual("Monitored contact address for a person", "عنوان مراقب للتواصل مع إنسان"),
        "The path to a person that WhatsApp's policy requires.",
        value_type="email",
    ),
    Setting(
        "wacloud.reply.max_chars",
        Bilingual("Longest message", "أطول رسالة"),
        "4096 characters: developers.facebook.com .../messages/text-messages, 23 December 2026.",
        maximum=4096,
        minimum=1,
        default=4096,
    ),
)
