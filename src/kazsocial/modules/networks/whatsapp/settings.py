"""Settings WhatsApp floors are judged from. Empty refuses.

Meta states no number an organisation sets here, so neither has a maximum.
"""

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


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "whatsapp.contact.email",
        Bilingual("A person to reach about automated replies",
                  "جهة تواصل بشرية بشأن الردود الآلية"),
        "The escalation path the Business Messaging Policy, section 2, asks for.",
        value_type="email",
    ),
    Setting(
        "whatsapp.policy.acknowledged",
        Bilingual("The organisation may use WhatsApp under Meta's rules",
                  "يحق للمنظمة استخدام واتساب وفق قواعد Meta"),
        "Type yes after reading the Business Messaging Policy and the Meta Terms for "
        "WhatsApp Business Platform: the organisation is not a prohibited one, sells no "
        "prohibited good, offers no general-purpose assistant, and uses a Solution "
        "Provider if it is a government entity.",
    ),
)
