"""Event types that only X has. A shared event names the network in its payload."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("x.token_refreshed", B("X token refreshed", "جُدّد رمز الوصول إلى إكس")),
    Declaration("x.token_failed", B("X token failed", "فشل رمز الوصول إلى إكس")),
    Declaration("x.chat_received", B("X Chat message received", "وصلت رسالة في محادثات إكس")),
    Declaration("x.chat_sent", B("X Chat message sent", "أُرسلت رسالة في محادثات إكس")),
    Declaration("x.monitor_matched", B("Monitor found a post", "رصدت المراقبة منشورًا")),
    Declaration("x.community_note_detected", B("Community Note detected", "رُصدت ملاحظة مجتمع")),
)
