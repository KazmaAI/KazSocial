"""Bounds a profile cannot raise.

``slack.link.code_minutes`` is the starter's own bound. Slack does not state
how long a one-time code lasts. ``slack.message.max_chars`` is Slack's
recommendation for ``text``, taken at the stricter figure. See TERMS.md.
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
    #: What applies while the organisation has stored nothing.
    default: int | None = None


SETTINGS = (
    Setting(
        "slack.link.code_minutes",
        Bilingual("Minutes a link code stays valid", "دقائق صلاحية رمز الربط"),
        "At most 30. A profile may set fewer. It cannot set more. "
        "Slack does not state this number. It is the starter's own bound.",
        maximum=30,
        minimum=1,
    ),
    Setting(
        "slack.message.max_chars",
        Bilingual("Maximum characters in a message", "الحد الأقصى لأحرف الرسالة"),
        "chat.postMessage says to limit text to 4000 characters for best results, "
        "and truncates past 40000. Read 2026-12-17 at "
        "https://docs.slack.dev/reference/methods/chat.postMessage. "
        "4000 is the stricter reading of that recommendation. "
        "A profile cannot set more. No minimum is declared.",
        maximum=4000,
        default=4000,
    ),
)
