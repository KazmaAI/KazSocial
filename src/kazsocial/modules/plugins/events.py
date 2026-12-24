"""The event types this module writes when a plugin is installed or changed."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("plugins.installed", B("Plugin installed", "ثُبّتت إضافة")),
    Declaration("plugins.enabled", B("Plugin enabled", "فُعّلت إضافة")),
    Declaration("plugins.disabled", B("Plugin disabled", "عُطّلت إضافة")),
    Declaration("plugins.removed", B("Plugin removed", "أُزيلت إضافة")),
)
