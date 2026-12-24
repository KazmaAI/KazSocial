"""The event types this module writes when moderation flags something."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("moderation.flagged", B("Moderation flagged content", "نبّه الإشراف إلى محتوى")),
)
