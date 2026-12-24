"""Settings tenancy declares.

``tenancy.contact.email`` is plain text the organisation types. It is an
email, not a token. The general token pattern is not widened to accept it.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the declared type of its value."""

    id: str
    title: Bilingual
    notes: str = ""
    value_type: str = ""


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "tenancy.contact.email",
        Bilingual("Monitored contact address", "عنوان التواصل المراقب"),
        "An email the organisation types. No maximum.",
        value_type="email",
    ),
)
