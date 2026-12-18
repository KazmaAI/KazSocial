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
)
