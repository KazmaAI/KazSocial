"""Settings moderation declares.

A setting holds a reference to a secret, never the secret.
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
    value_type: str = ""


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "moderation.links.web_risk_key",
        Bilingual("Check links with Google Web Risk", "فحص الروابط عبر Google Web Risk"),
        "Unset: off. To turn it on, keep the organisation's own Web Risk API key in the vault "
        "and write the reference's 32 hexadecimal characters here. Each link of a reply is "
        "then sent to Google.",
        value_type="token",
    ),
)
