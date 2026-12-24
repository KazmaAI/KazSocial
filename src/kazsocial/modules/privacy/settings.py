"""Settings privacy declares.

``privacy.residency.region`` is the place the organisation names when a profile
enforces residency. The profile does not invent the place.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id and its title."""

    id: str
    title: Bilingual
    notes: str = ""


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "privacy.residency.region",
        Bilingual("Residency region", "منطقة الإقامة"),
        "The country or region where this organisation keeps its data.",
    ),
)
