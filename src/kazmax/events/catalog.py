"""The catalogue of every domain event type, with its title in English and Arabic.

An event type is ``<subject>.<what happened>``. A new event is added here before anything emits it;
webhook subscriptions, notification rules and the audit log refer to these names.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B

#: Every event type KazmaX emits.
EVENT_TYPES: dict[str, B] = {
    # Tenancy
    "tenant.created": B("Organisation created", "أُنشئت جهة"),
    "workspace.created": B("Workspace created", "أُنشئت مساحة عمل"),
    "member.invited": B("Member invited", "دُعي عضو"),
    "member.joined": B("Member joined", "انضم عضو"),
    "member.removed": B("Member removed", "أُزيل عضو"),
    "role.changed": B("Role changed", "تغيّر دور"),
    # Identity
    "sign_in.succeeded": B("Sign-in succeeded", "نجح تسجيل الدخول"),
    "sign_in.failed": B("Sign-in failed", "فشل تسجيل الدخول"),
    "api_key.created": B("API key created", "أُنشئ مفتاح للواجهة البرمجية"),
    "api_key.revoked": B("API key revoked", "أُلغي مفتاح للواجهة البرمجية"),
    # X accounts
    "x_account.connected": B("X account connected", "رُبط حساب على إكس"),
    "x_account.disconnected": B("X account disconnected", "فُصل حساب على إكس"),
    "x_account.restricted": B("X account restricted", "قُيّد حساب على إكس"),
    "x_account.access_revoked": B("Access to an X account revoked", "أُلغي الوصول إلى حساب على إكس"),
    "x_token.refreshed": B("X token refreshed", "جُدّد رمز الوصول إلى إكس"),
    "x_token.failed": B("X token failed", "فشل رمز الوصول إلى إكس"),
    # Drafts and approvals
    "draft.created": B("Draft created", "أُنشئت مسودة"),
    "draft.updated": B("Draft updated", "عُدّلت مسودة"),
    "approval.requested": B("Approval requested", "طُلبت موافقة"),
    "approval.decided": B("Approval decided", "صدر قرار في طلب موافقة"),
    "approval.expired": B("Approval expired", "انتهت مهلة طلب موافقة"),
    # Posts
    "post.scheduled": B("Post scheduled", "جُدول منشور"),
    "post.published": B("Post published", "نُشر منشور"),
    "post.failed": B("Post failed", "فشل نشر منشور"),
    "post.outcome_unknown": B("Post outcome unknown", "نتيجة نشر منشور غير معروفة"),
    "post.deleted": B("Post deleted", "حُذف منشور"),
    "reply.published": B("Reply published", "نُشر رد"),
    # Incoming
    "mention.received": B("Mention received", "وصلت إشارة إلى الحساب"),
    "dm.received": B("Direct message received", "وصلت رسالة خاصة"),
    "dm.sent": B("Direct message sent", "أُرسلت رسالة خاصة"),
    "chat.received": B("X Chat message received", "وصلت رسالة في محادثات إكس"),
    "chat.sent": B("X Chat message sent", "أُرسلت رسالة في محادثات إكس"),
    "monitor.matched": B("Monitor found a post", "رصدت المراقبة منشورًا"),
    "community_note.detected": B("Community Note detected", "رُصدت ملاحظة مجتمع"),
    # Limits
    "quota.near_limit": B("Quota near its limit", "الحصة تقترب من حدها"),
    "quota.exhausted": B("Quota exhausted", "نفدت الحصة"),
    "model.budget_near_limit": B("Model budget near its limit", "ميزانية النموذج تقترب من حدها"),
    "model.fallback_used": B("Fallback model used", "استُخدم النموذج البديل"),
    # Stop switch
    "kill_switch.engaged": B("Stop-all switch engaged", "فُعّل مفتاح الإيقاف الشامل"),
    "kill_switch.released": B("Stop-all switch released", "أُلغي تفعيل مفتاح الإيقاف الشامل"),
    # Memory
    "memory.fact_added": B("Memory fact added", "أُضيفت معلومة إلى الذاكرة"),
    "memory.fact_changed": B("Memory fact changed", "تغيّرت معلومة في الذاكرة"),
    "memory.forgotten": B("Memory forgotten", "حُذفت معلومات من الذاكرة نهائيًا"),
    "audience.person_seen": B("Audience member seen", "رُصد شخص من الجمهور"),
    # Privacy
    "x_compliance.deletion_applied": B("Deletion on X applied", "طُبّق حذف جرى على إكس"),
    "dsr.received": B("Data subject request received", "ورد طلب من صاحب بيانات"),
    "dsr.completed": B("Data subject request completed", "اكتمل طلب صاحب البيانات"),
    "dsr.rejected": B("Data subject request rejected", "رُفض طلب صاحب البيانات"),
    "legal_hold.placed": B("Legal hold placed", "فُرض حفظ قانوني"),
    "legal_hold.released": B("Legal hold released", "رُفع حفظ قانوني"),
    "retention.applied": B("Retention rule applied", "طُبّقت قاعدة احتفاظ"),
    "consent.recorded": B("Consent recorded", "سُجّلت موافقة"),
    "consent.withdrawn": B("Consent withdrawn", "سُحبت موافقة"),
    "breach.recorded": B("Data breach recorded", "سُجّل خرق للبيانات"),
    "tenant.offboarded": B("Organisation's data erased", "مُحيت بيانات جهة"),
    # Safety
    "moderation.flagged": B("Moderation flagged content", "نبّه الإشراف إلى محتوى"),
    "escalation.raised": B("Escalation raised", "رُفع تصعيد"),
    # Operations
    "webhook.failed": B("Webhook delivery failed", "فشل تسليم خطاف ويب"),
    "webhook.endpoint_disabled": B("Webhook endpoint disabled", "عُطّلت نقطة استقبال خطاف ويب"),
    "alert.fired": B("Alert fired", "أُطلق تنبيه"),
    "alert.resolved": B("Alert resolved", "زال سبب التنبيه"),
    "plugin.installed": B("Plugin installed", "ثُبّتت إضافة"),
    "plugin.enabled": B("Plugin enabled", "فُعّلت إضافة"),
    "plugin.disabled": B("Plugin disabled", "عُطّلت إضافة"),
    "plugin.removed": B("Plugin removed", "أُزيلت إضافة"),
    "job.dead_lettered": B("Job moved to dead letters", "نُقلت مهمة إلى قائمة المهام المتعثرة"),
    "effect.outcome_unknown": B("Action outcome unknown", "نتيجة إجراء خارجي غير معروفة"),
    "effect.reconciled": B("Unknown outcome settled", "حُسمت نتيجة إجراء غير معروفة"),
    "secret.rotated": B("Secret rotated", "جرى تدوير سر"),
    "encryption_key.rotated": B("Encryption key rotated", "جرى تدوير مفتاح تشفير"),
    "config.changed": B("Setting changed", "تغيّر إعداد"),
    "feature_flag.changed": B("Feature flag changed", "تغيّر مفتاح ميزة"),
    "audit.exported": B("Audit log exported", "صُدّر سجل التدقيق"),
    "audit.chain_broken": B("Audit chain broken", "انكسرت سلسلة سجل التدقيق"),
    "backup.completed": B("Backup completed", "اكتمل نسخ احتياطي"),
    "backup.failed": B("Backup failed", "فشل نسخ احتياطي"),
    "restore_drill.completed": B("Restore drill completed", "اكتمل تمرين استعادة"),
    "migration.applied": B("Database migration applied", "طُبّق ترحيل لقاعدة البيانات"),
    "object.malware_found": B("Malware found in an upload", "عُثر على برمجية خبيثة في ملف مرفوع"),
    # Scheduling and campaigns
    "schedule.paused": B("Schedule paused", "أُوقف جدول مؤقتًا"),
    "schedule.resumed": B("Schedule resumed", "استُؤنف جدول"),
    "campaign.started": B("Campaign started", "بدأت حملة"),
    "campaign.paused": B("Campaign paused", "أُوقفت حملة مؤقتًا"),
    "campaign.resumed": B("Campaign resumed", "استُؤنفت حملة"),
    "campaign.cancelled": B("Campaign cancelled", "أُلغيت حملة"),
    "campaign.finished": B("Campaign finished", "انتهت حملة"),
    # Metering
    "plan.changed": B("Plan changed", "تغيّرت الباقة"),
    "invoice.issued": B("Invoice issued", "صدرت فاتورة"),
}


def is_known(event_type: str) -> bool:
    """Whether *event_type* is in the catalogue."""
    return event_type in EVENT_TYPES
