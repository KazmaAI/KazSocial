"""The profiles this module ships.

Each entry's data file is ``profiles/<id>.toml`` next to this file. An outside
module registers its own in the same way.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

PROFILES: tuple[Declaration, ...] = (
    Declaration("profiles.personal", B("Personal", "شخصي")),
    Declaration("profiles.company", B("Company / Small business", "شركة / منشأة صغيرة")),
    Declaration("profiles.corporate", B("Corporate", "مؤسسي")),
    Declaration("profiles.government", B("Government", "حكومي")),
)
