"""Profiles this module registers."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

PROFILES = (
    Declaration("wacloud.profile", B("Whatsapp", "واتساب")),
)
