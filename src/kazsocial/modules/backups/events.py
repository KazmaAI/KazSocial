"""The event types this module writes when a backup or a restore drill finishes."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("backups.completed", B("Backup completed", "اكتمل نسخ احتياطي")),
    Declaration("backups.failed", B("Backup failed", "فشل نسخ احتياطي")),
    Declaration("backups.restore_drill_completed", B("Restore drill completed", "اكتمل تمرين استعادة")),
)
