"""Feature flags: declared once here, switched per install, organisation or workspace.

A flag turns a capability on or off (``feature_flags``); it never replaces a permission or a policy.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Bilingual as B

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class FeatureFlag:
    key: str
    title: B
    default: bool = False


def _f(key: str, title: B, default: bool = False) -> FeatureFlag:
    return FeatureFlag(key, title, default)


#: Every feature flag.
FLAGS: dict[str, FeatureFlag] = {f.key: f for f in (
    _f("autonomous_replies",
       B("Replies without approval where policy allows",
         "ردود دون موافقة حيث تسمح السياسة")),
    _f("audience_memory", B("Memory of the audience", "ذاكرة الجمهور"), True),
    _f("direct_messages", B("Direct messages", "الرسائل الخاصة")),
    _f("x_chat", B("X Chat", "محادثات إكس")),
    _f("unified_inbox", B("Unified inbox", "صندوق الوارد الموحّد"), True),
    _f("monitors", B("Monitors of searches and keywords", "مراقبة عمليات البحث والكلمات"), True),
    _f("community_notes", B("Community Notes", "ملاحظات المجتمع")),
    _f("campaigns", B("Campaigns", "الحملات"), True),
    _f("posting_slots", B("Posting slots", "مواعيد النشر"), True),
    _f("hijri_dates", B("Hijri dates beside Gregorian ones", "التواريخ الهجرية بجانب الميلادية"), True),
    _f("knowledge_base", B("Knowledge base", "قاعدة المعرفة"), True),
    _f("analytics", B("Analytics and reports", "التحليلات والتقارير"), True),
    _f("public_api", B("Public API", "الواجهة البرمجية العامة"), True),
    _f("webhooks", B("Webhooks", "خطافات الويب"), True),
    _f("event_bus", B("Events to an outside bus", "إرسال الأحداث إلى ناقل خارجي")),
    _f("siem_forwarding", B("Forwarding to a SIEM", "الإرسال إلى نظام SIEM")),
    _f("plugins", B("Plugins", "الإضافات")),
    _f("evals", B("Evaluations", "التقييمات")),
    _f("billing", B("Billing", "الفوترة")),
)}


class FeatureFlags:
    """The one answer to "is this feature on here?"."""

    async def is_enabled(self, ctx: Context, key: str) -> bool:
        """The flag for ``ctx``'s workspace, else its organisation, else the install, else its default."""
        not_wired("config.feature_flags")

    async def set(self, ctx: Context, key: str, enabled: bool, *, rollout_percent: int = 100) -> None:
        """Switch a flag for ``ctx``'s organisation (or its workspace when bound)."""
        not_wired("config.feature_flags")
