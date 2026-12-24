"""The event types this module writes for migrations and uploaded files."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("storage.migration_applied", B("Database migration applied", "طُبّق ترحيل لقاعدة البيانات")),
    Declaration("objects.malware_found",
                B("Malware found in an upload", "عُثر على برمجية خبيثة في ملف مرفوع")),
)
