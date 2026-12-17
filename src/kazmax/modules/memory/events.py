"""The event types this module writes when memory changes."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

EVENTS = (
    Declaration("memory.fact_added", B("Memory fact added", "أُضيفت معلومة إلى الذاكرة")),
    Declaration("memory.fact_changed", B("Memory fact changed", "تغيّرت معلومة في الذاكرة")),
    Declaration("memory.forgotten", B("Memory forgotten", "حُذفت معلومات من الذاكرة نهائيًا")),
)
