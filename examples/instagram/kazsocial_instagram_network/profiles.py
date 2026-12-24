"""Profiles this module registers."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

PROFILES = (
    Declaration("igdm.profile", B("Instagram", "إنستغرام")),
)
