"""The event types this module writes for sign-in and API keys."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("identity.sign_in_succeeded", B("Sign-in succeeded", "نجح تسجيل الدخول")),
    Declaration("identity.sign_in_failed", B("Sign-in failed", "فشل تسجيل الدخول")),
    Declaration("identity.api_key_created", B("API key created", "أُنشئ مفتاح للواجهة البرمجية")),
    Declaration("identity.api_key_revoked", B("API key revoked", "أُلغي مفتاح للواجهة البرمجية")),
)
