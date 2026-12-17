"""Feature flags that only X has."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

FLAGS = (
    Declaration("x.community_notes", B("Community Notes", "ملاحظات المجتمع")),
)
