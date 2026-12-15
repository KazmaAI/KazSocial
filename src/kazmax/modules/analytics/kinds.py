"""Shared metrics. A metric only one platform has is registered by that platform.

``X_QUOTA_USED`` is not in ``METRICS``. Step 6 moves it to the X module as
``x.quota_used``.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

#: Not a shared metric. Step 6 registers ``x.quota_used`` and this constant goes.
X_QUOTA_USED = "x_quota_used"

METRICS = (
    Declaration("analytics.impressions", B("Impressions", "مرات الظهور")),
    Declaration("analytics.engagements", B("Engagements", "التفاعلات")),
    Declaration("analytics.engagement_rate", B("Engagement rate", "معدل التفاعل")),
    Declaration("analytics.likes", B("Likes", "الإعجابات")),
    Declaration("analytics.replies", B("Replies", "الردود")),
    Declaration("analytics.reposts", B("Reposts", "إعادات النشر")),
    Declaration("analytics.quotes", B("Quotes", "الاقتباسات")),
    Declaration("analytics.bookmarks", B("Bookmarks", "الإشارات المرجعية")),
    Declaration("analytics.profile_visits", B("Profile visits", "زيارات الملف الشخصي")),
    Declaration("analytics.link_clicks", B("Link clicks", "النقرات على الروابط")),
    Declaration("analytics.video_views", B("Video views", "مشاهدات الفيديو")),
    Declaration("analytics.followers", B("Followers", "المتابعون")),
    Declaration("analytics.follower_growth", B("Follower growth", "نمو المتابعين")),
    Declaration("analytics.mentions", B("Mentions", "الإشارات")),
    Declaration("analytics.response_time", B("Response time", "زمن الاستجابة")),
    Declaration("analytics.response_rate", B("Response rate", "معدل الاستجابة")),
    Declaration("analytics.approval_time", B("Approval time", "زمن الاعتماد")),
    Declaration("analytics.sentiment_score", B("Sentiment", "المشاعر العامة")),
    Declaration("analytics.share_of_voice", B("Share of voice", "حصة الحضور")),
    Declaration("analytics.drafts_created", B("Drafts written", "المسودات المكتوبة")),
    Declaration("analytics.drafts_approved", B("Drafts approved", "المسودات المعتمدة")),
    Declaration("analytics.drafts_edited", B("Drafts edited", "المسودات المعدّلة")),
    Declaration("analytics.drafts_rejected", B("Drafts rejected", "المسودات المرفوضة")),
    Declaration("analytics.escalations", B("Escalations", "حالات التصعيد")),
    Declaration("analytics.moderation_flags", B("Moderation flags", "تنبيهات الإشراف")),
    Declaration("analytics.model_cost", B("Model cost", "تكلفة النماذج")),
)
