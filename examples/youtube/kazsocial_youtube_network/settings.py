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


# YouTube states no maximum comment length in its reference, so none is declared.
SETTINGS: tuple[Setting, ...] = (
    Setting(
        "youtube.automation.consent",
        Bilingual("Consent to automated replies", "الموافقة على الردود الآلية"),
        "Set to given only when the channel owner expressly consented.",
        value_type="choice",
        choices=("given", "not_given"),
    ),
)
