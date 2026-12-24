"""Settings this network owns. A profile may set a lower maximum. Not a higher one."""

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
    value_type: str = ""
    choices: tuple[str, ...] = ()
    #: What applies while the organisation has stored nothing.
    default: int | None = None


# Add a numeric Setting only when the platform's own documentation states a
# maximum. Do not invent a number. A profile may then set a lower value, not
# a higher one. Plain text the organisation types, such as a monitored contact
# address, is a setting with no maximum. Declare its value_type. An email is
# not a token: the general pattern stays [A-Za-z0-9_.]+.
SETTINGS: tuple[Setting, ...] = (
    Setting(
        "place.contact.email",
        Bilingual("Monitored contact address", "عنوان التواصل المراقب"),
        "Plain text the organisation types. No maximum. Validated as an email.",
        value_type="email",
    ),
    # The made-up platform states 500. Replace it with your platform's number.
    # An organisation may store a lower one. The adapter enforces what it stored.
    Setting(
        "place.reply.max_chars",
        Bilingual("Longest reply", "أطول رد"),
        "Characters in one reply. At most 500, this made-up platform's number.",
        maximum=500,
        minimum=1,
        default=500,
    ),
)
