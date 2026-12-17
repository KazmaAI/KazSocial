"""Settings the governor declares.

These are choices a profile may set. They do not loosen a floor.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazmax.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id and its title."""

    id: str
    title: Bilingual
    notes: str = ""


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "governor.public_approval",
        Bilingual("Approval of a public action", "اعتماد الفعل العلني"),
        "none, or required. Required does not waive a floor.",
    ),
    Setting(
        "governor.circuit.default",
        Bilingual("Default circuit", "الدائرة الافتراضية"),
        "open, allowlist or closed.",
    ),
)
