"""The event types this module writes when a secret or a key is rotated."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("security.secret_rotated", B("Secret rotated", "جرى تدوير سر")),
    Declaration("security.encryption_key_rotated", B("Encryption key rotated", "جرى تدوير مفتاح تشفير")),
)
