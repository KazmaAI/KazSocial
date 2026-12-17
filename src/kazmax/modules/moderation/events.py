"""The event types this module writes when moderation flags something."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

EVENTS = (
    Declaration("moderation.flagged", B("Moderation flagged content", "نبّه الإشراف إلى محتوى")),
)
