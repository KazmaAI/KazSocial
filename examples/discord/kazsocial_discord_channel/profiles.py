"""Profiles this module registers.

Each item is a ``Declaration``: an id and a title in English and Arabic.
The id is the file ``profiles/<id>.toml``. The file's titles are this title.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

PROFILES = (
    Declaration("discord.profile", B("Discord channel", "قناة ديسكورد")),
)
