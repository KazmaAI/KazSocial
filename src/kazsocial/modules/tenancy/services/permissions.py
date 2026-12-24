"""The permission catalogue: every action of every area, named in English and Arabic.

A permission id is ``<subject>.<verb>`` (``post.publish``). Ids never change
once published. The REST routes (``kazsocial.api.routes``), the admin pages
(``kazsocial.ui.pages``), the chat commands and the built-in roles all name
permissions from here, and a test holds them to it.

Operator permissions (``operator.*``) exist only in the operator's own
organisation of a multi-tenant install; no customer role holds them.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B

#: (area, permission id, English, Arabic), grouped as the role editor shows them.
_CATALOGUE: tuple[tuple[str, str, str, str], ...] = (
    # --- organisation ---
    ("tenancy", "dashboard.view", "See the dashboard", "عرض لوحة المتابعة"),
    ("tenancy", "tenant.view", "See the organisation's profile", "عرض ملف الجهة"),
    ("tenancy", "tenant.manage", "Change the organisation's profile and branding", "تعديل ملف الجهة وهويتها"),
    ("tenancy", "tenant.export", "Export all of the organisation's data", "تصدير جميع بيانات الجهة"),
    ("tenancy", "tenant.delete", "Delete the organisation", "حذف الجهة"),
    ("tenancy", "tenant.transfer", "Transfer ownership of the organisation", "نقل ملكية الجهة"),
    ("tenancy", "org_unit.view", "See the organisation structure", "عرض الهيكل التنظيمي"),
    ("tenancy", "org_unit.manage", "Change the organisation structure", "تعديل الهيكل التنظيمي"),
    ("tenancy", "workspace.view", "See workspaces", "عرض مساحات العمل"),
    ("tenancy", "workspace.create", "Create workspaces", "إنشاء مساحات العمل"),
    ("tenancy", "workspace.manage", "Change and archive workspaces", "تعديل مساحات العمل وأرشفتها"),
    ("tenancy", "workspace.delete", "Delete workspaces", "حذف مساحات العمل"),
    ("tenancy", "member.view", "See members", "عرض الأعضاء"),
    ("tenancy", "member.invite", "Invite members", "دعوة الأعضاء"),
    ("tenancy", "member.manage", "Change and suspend members", "تعديل الأعضاء وتعليقهم"),
    ("tenancy", "member.remove", "Remove members", "إزالة الأعضاء"),
    ("tenancy", "member.impersonate", "Act as a member, with their consent", "التصرّف بصفة عضو بموافقته"),
    ("tenancy", "role.view", "See roles and who holds them", "عرض الأدوار ومن يحملها"),
    ("tenancy", "role.manage", "Create and change custom roles", "إنشاء الأدوار المخصّصة وتعديلها"),
    ("tenancy", "role.assign", "Give and take back roles", "منح الأدوار وسحبها"),
    (
        "tenancy",
        "domain.manage",
        "Verify domains and set who may join",
        "توثيق النطاقات وتحديد من يمكنه الانضمام",
    ),
    ("tenancy", "settings.view", "See settings", "عرض الإعدادات"),
    ("tenancy", "settings.manage", "Change settings", "تعديل الإعدادات"),
    ("tenancy", "feature_flag.manage", "Turn features on and off", "تشغيل الميزات وإيقافها"),
    (
        "tenancy",
        "profile.self",
        "Manage your own profile, preferences and sign-in",
        "إدارة ملفك وتفضيلاتك وطرق دخولك",
    ),
    # --- identity ---
    ("identity", "sso.manage", "Manage single sign-on and directories", "إدارة الدخول الموحّد والأدلة"),
    ("identity", "scim.manage", "Manage user provisioning (SCIM)", "إدارة تزويد المستخدمين (SCIM)"),
    ("identity", "security_policy.view", "See sign-in and security policies", "عرض سياسات الدخول والأمان"),
    (
        "identity",
        "security_policy.manage",
        "Change sign-in and security policies",
        "تعديل سياسات الدخول والأمان",
    ),
    ("identity", "session.manage", "Sign other members out", "إنهاء جلسات الأعضاء الآخرين"),
    ("identity", "api_key.view", "See API keys", "عرض مفاتيح الواجهة البرمجية"),
    (
        "identity",
        "api_key.manage",
        "Create and revoke organisation API keys",
        "إنشاء مفاتيح الواجهة البرمجية للجهة وإلغاؤها",
    ),
    ("identity", "api_key.own", "Create your own personal API keys", "إنشاء مفاتيح واجهة برمجية شخصية"),
    ("identity", "service_account.manage", "Manage service accounts", "إدارة حسابات الخدمة"),
    (
        "identity",
        "oauth_app.manage",
        "Manage connected third-party apps",
        "إدارة التطبيقات الخارجية المرتبطة",
    ),
    ("identity", "break_glass.use", "Use emergency access", "استخدام الوصول الطارئ"),
    # --- authorisation governance ---
    ("authz", "access_review.manage", "Run access reviews", "إجراء مراجعات الصلاحيات"),
    ("authz", "elevation.request", "Ask for temporary higher access", "طلب صلاحيات أعلى مؤقتة"),
    ("authz", "elevation.approve", "Approve temporary higher access", "اعتماد الصلاحيات الأعلى المؤقتة"),
    # --- X accounts and posting ---
    ("x", "network_app.view", "See network developer apps", "عرض تطبيقات المطوّرين على المنصة"),
    ("x", "network_app.manage", "Manage network developer apps", "إدارة تطبيقات المطوّرين على المنصة"),
    ("x", "network_account.view", "See connected accounts", "عرض الحسابات المتصلة"),
    ("x", "network_account.connect", "Connect and disconnect accounts", "ربط الحسابات المتصلة وفصلها"),
    ("x", "network_account.manage", "Change connected-account settings", "تعديل إعدادات الحسابات المتصلة"),
    (
        "x",
        "network_account.profile",
        "Edit the account profile (name, bio, picture)",
        "تعديل ملف الحساب (الاسم والنبذة والصورة)",
    ),
    ("x", "post.view", "See posts", "عرض المنشورات"),
    ("x", "post.publish", "Publish posts", "نشر المنشورات"),
    ("x", "post.schedule", "Schedule posts", "جدولة المنشورات"),
    ("x", "post.edit", "Edit published posts where the network allows it",
     "تعديل المنشورات بعد نشرها حيث تسمح الشبكة"),
    ("x", "post.delete", "Delete posts on the network", "حذف المنشورات من الشبكة"),
    ("x", "post.pin", "Pin posts to the profile", "تثبيت المنشورات في الملف"),
    ("x", "reply.publish", "Publish replies", "نشر الردود"),
    ("x", "quote.publish", "Publish quote posts", "نشر الاقتباسات"),
    ("x", "repost.manage", "Repost and undo reposts", "إعادة النشر والتراجع عنها"),
    ("x", "draft.view", "See drafts", "عرض المسودات"),
    ("x", "draft.create", "Write drafts", "كتابة المسودات"),
    ("x", "draft.edit", "Edit drafts", "تعديل المسودات"),
    ("x", "draft.delete", "Delete drafts", "حذف المسودات"),
    ("x", "draft.comment", "Comment on drafts", "التعليق على المسودات"),
    ("x", "media.view", "See media", "عرض الوسائط"),
    ("x", "media.upload", "Upload media and set its alt text", "رفع الوسائط وكتابة نصها البديل"),
    ("x", "media.delete", "Delete media", "حذف الوسائط"),
    ("x", "mention.view", "See mentions", "عرض الإشارات"),
    ("x", "mention.manage", "Assign and dismiss mentions", "إسناد الإشارات وتجاهلها"),
    ("x", "dm.view", "Read direct messages", "قراءة الرسائل الخاصة"),
    ("x", "dm.send", "Send direct messages", "إرسال الرسائل الخاصة"),
    ("x", "list.view", "See network lists", "عرض قوائم الشبكة"),
    ("x", "list.manage", "Manage network lists", "إدارة قوائم الشبكة"),
    ("x", "space.view", "See audio spaces", "عرض المساحات الصوتية"),
    ("x", "community.view", "See communities", "عرض المجتمعات"),
    ("x", "community.post", "Post in communities", "النشر في المجتمعات"),
    ("x", "bookmark.view", "See bookmarks", "عرض الإشارات المرجعية"),
    ("x", "bookmark.manage", "Add and remove bookmarks", "إضافة الإشارات المرجعية وإزالتها"),
    ("x", "like.manage", "Like and unlike posts", "الإعجاب بالمنشورات وإلغاؤه"),
    ("x", "follow.manage", "Follow and unfollow accounts", "متابعة الحسابات وإلغاء متابعتها"),
    ("x", "block.manage", "Block and mute accounts", "حظر الحسابات وكتمها"),
    ("x", "monitor.view", "See monitors and stream rules", "عرض قواعد الرصد والبث"),
    ("x", "monitor.manage", "Manage monitors and stream rules", "إدارة قواعد الرصد والبث"),
    ("x", "quota.view", "See the network API plan and quota", "عرض باقة واجهة الشبكة وحصتها"),
    ("x", "compliance.view", "See network compliance jobs", "عرض مهام امتثال الشبكة"),
    ("x", "compliance.manage", "Run network compliance jobs", "تشغيل مهام امتثال الشبكة"),
    ("x", "network_note.view", "See public notes on posts", "عرض الملاحظات العلنية على المنشورات"),
    ("x", "network_note.write", "Write public notes on posts", "كتابة الملاحظات العلنية على المنشورات"),
    # --- behaviour ---
    ("behaviour", "behaviour.view", "See personas, voice and rules", "عرض الشخصيات والنبرة والقواعد"),
    ("behaviour", "behaviour.manage", "Change personas, voice and rules", "تعديل الشخصيات والنبرة والقواعد"),
    ("behaviour", "stance.manage", "Change stances and subject policies", "تعديل المواقف وسياسات المواضيع"),
    ("behaviour", "template.manage", "Manage response templates", "إدارة قوالب الردود"),
    ("behaviour", "escalation.view", "See escalations", "عرض حالات التصعيد"),
    ("behaviour", "escalation.manage", "Assign and resolve escalations", "إسناد حالات التصعيد وإغلاقها"),
    ("behaviour", "crisis.activate", "Turn crisis mode on and off", "تفعيل وضع الأزمة وإيقافه"),
    # --- approvals ---
    ("approvals", "approval.view", "See approval requests", "عرض طلبات الاعتماد"),
    ("approvals", "approval.request", "Submit for approval", "الإرسال للاعتماد"),
    ("approvals", "approval.decide", "Approve and reject requests", "اعتماد الطلبات ورفضها"),
    ("approvals", "approval.edit_and_approve", "Edit a draft and approve it", "تعديل المسودة واعتمادها"),
    (
        "approvals",
        "approval.override",
        "Decide outside the approval chain in an emergency",
        "البتّ خارج سلسلة الاعتماد في حالات الطوارئ",
    ),
    ("approvals", "approval_policy.manage", "Manage approval policies", "إدارة سياسات الاعتماد"),
    ("approvals", "delegation.manage", "Manage others' delegations", "إدارة تفويضات الآخرين"),
    ("approvals", "kill_switch.view", "See the stop-all switch", "عرض مفتاح الإيقاف الشامل"),
    ("approvals", "kill_switch.engage", "Stop all posting", "إيقاف كل النشر"),
    ("approvals", "kill_switch.release", "Resume posting after a stop", "استئناف النشر بعد الإيقاف"),
    # --- agent ---
    ("agent", "agent.view", "See agent runs and tool calls", "عرض تشغيلات الوكيل واستدعاءات الأدوات"),
    ("agent", "agent.run", "Ask the agent to work", "تكليف الوكيل بالعمل"),
    ("agent", "tool_policy.manage", "Manage tool policies", "إدارة سياسات الأدوات"),
    ("agent", "prompt.view", "See prompts", "عرض الموجّهات"),
    ("agent", "prompt.manage", "Change prompts", "تعديل الموجّهات"),
    # --- memory ---
    ("memory", "audience.view", "See the audience", "عرض الجمهور"),
    ("memory", "audience.manage", "Change audience records", "تعديل سجلات الجمهور"),
    ("memory", "audience.note", "Write notes about people", "كتابة ملاحظات عن الأشخاص"),
    ("memory", "audience.export", "Export what is kept about a person", "تصدير ما يُحفظ عن شخص"),
    ("memory", "memory.view", "See memory", "عرض الذاكرة"),
    ("memory", "memory.edit", "Correct memory", "تصحيح الذاكرة"),
    ("memory", "memory.forget", "Forget from memory", "الحذف من الذاكرة"),
    ("memory", "memory.export", "Export memory", "تصدير الذاكرة"),
    # --- knowledge ---
    ("knowledge", "knowledge.view", "See knowledge", "عرض المعرفة"),
    ("knowledge", "knowledge.manage", "Manage knowledge", "إدارة المعرفة"),
    ("knowledge", "knowledge.approve", "Approve answers", "اعتماد الإجابات"),
    # --- models ---
    ("models", "model.view", "See models, routes and usage", "عرض النماذج والمسارات والاستخدام"),
    ("models", "model.manage", "Manage model providers and routes", "إدارة مزوّدي النماذج ومساراتها"),
    ("models", "budget.manage", "Manage model budgets", "إدارة ميزانيات النماذج"),
    # --- moderation ---
    ("moderation", "moderation.view", "See moderation results", "عرض نتائج الإشراف"),
    (
        "moderation",
        "moderation.manage",
        "Manage moderation policies and blocklists",
        "إدارة سياسات الإشراف وقوائم الحظر",
    ),
    ("moderation", "moderation.override", "Override a moderation result", "تجاوز نتيجة الإشراف"),
    # --- channels and notifications ---
    (
        "channels",
        "channel.view",
        "See chat-app connections and links",
        "عرض اتصالات تطبيقات المحادثة وروابطها",
    ),
    ("channels", "channel.manage", "Manage chat-app connections", "إدارة اتصالات تطبيقات المحادثة"),
    ("notifications", "notification.view", "See notification rules", "عرض قواعد الإشعارات"),
    ("notifications", "notification.manage", "Manage notification rules", "إدارة قواعد الإشعارات"),
    # --- scheduling ---
    (
        "scheduling",
        "schedule.view",
        "See schedules and the content calendar",
        "عرض جداول النشر وتقويم المحتوى",
    ),
    ("scheduling", "schedule.manage", "Manage schedules", "إدارة جداول النشر"),
    ("scheduling", "calendar.manage", "Manage calendars and holidays", "إدارة التقاويم والعطل"),
    ("scheduling", "campaign.view", "See campaigns", "عرض الحملات"),
    ("scheduling", "campaign.manage", "Plan campaigns", "تخطيط الحملات"),
    ("scheduling", "campaign.launch", "Launch and stop campaigns", "إطلاق الحملات وإيقافها"),
    # --- operations ---
    ("jobs", "job.view", "See background jobs", "عرض المهام الخلفية"),
    ("jobs", "job.manage", "Retry, replay and cancel background jobs", "إعادة المهام الخلفية وإلغاؤها"),
    ("effects", "effect.view", "See outward actions and their outcomes", "عرض الإجراءات الخارجية ونتائجها"),
    (
        "effects",
        "effect.resolve",
        "Record the checked outcome of an unknown action",
        "تسجيل النتيجة المتحقَّق منها لإجراء غير معروف النتيجة",
    ),
    ("audit", "audit.view", "See the audit log", "عرض سجل التدقيق"),
    ("audit", "audit.export", "Export the audit log", "تصدير سجل التدقيق"),
    # --- privacy ---
    ("privacy", "privacy.view", "See privacy records", "عرض سجلات الخصوصية"),
    ("privacy", "retention.manage", "Manage retention policies", "إدارة سياسات الاحتفاظ"),
    ("privacy", "legal_hold.place", "Place legal holds", "فرض التحفّظات القانونية"),
    ("privacy", "legal_hold.release", "Release legal holds", "رفع التحفّظات القانونية"),
    ("privacy", "dsr.manage", "Handle data subject requests", "معالجة طلبات أصحاب البيانات"),
    ("privacy", "consent.manage", "Record consent", "تسجيل الموافقات"),
    (
        "privacy",
        "processing_record.manage",
        "Keep the record of processing activities",
        "حفظ سجل أنشطة المعالجة",
    ),
    ("privacy", "breach.manage", "Keep the data breach register", "حفظ سجل حوادث خرق البيانات"),
    # --- security ---
    ("security", "security.view", "See security events and keys", "عرض الأحداث الأمنية والمفاتيح"),
    ("security", "secret.view", "See secret references (never values)", "عرض مراجع الأسرار (دون قيمها)"),
    ("security", "secret.manage", "Set and rotate secrets", "تعيين الأسرار وتدويرها"),
    ("security", "key.rotate", "Rotate encryption keys", "تدوير مفاتيح التشفير"),
    ("security", "siem.manage", "Manage forwarding to the SIEM", "إدارة إرسال الأحداث إلى نظام SIEM"),
    ("security", "backup.view", "See backups and restore drills", "عرض النسخ الاحتياطية وتجارب الاستعادة"),
    ("security", "backup.manage", "Run backups, restores and restore drills",
     "تشغيل النسخ الاحتياطي والاستعادة وتجاربها"),
    # --- events and webhooks ---
    ("events", "event.view", "See events", "عرض الأحداث"),
    ("events", "webhook.view", "See webhooks and deliveries", "عرض خطافات الويب وتسليماتها"),
    ("events", "webhook.manage", "Manage webhooks", "إدارة خطافات الويب"),
    # --- observability ---
    ("observability", "health.view", "See system health", "عرض سلامة النظام"),
    ("observability", "alert.view", "See alerts", "عرض التنبيهات"),
    ("observability", "alert.manage", "Acknowledge and resolve alerts", "الإقرار بالتنبيهات وإغلاقها"),
    # --- metering ---
    ("metering", "billing.view", "See plan, usage and invoices", "عرض الباقة والاستخدام والفواتير"),
    ("metering", "billing.manage", "Change the plan and billing", "تغيير الباقة والفوترة"),
    # --- analytics ---
    ("analytics", "analytics.view", "See analytics", "عرض التحليلات"),
    ("analytics", "report.view", "See reports", "عرض التقارير"),
    ("analytics", "report.manage", "Build and schedule reports", "إعداد التقارير وجدولتها"),
    ("analytics", "saved_view.manage", "Save shared views", "حفظ العروض المشتركة"),
    # --- plugins ---
    ("plugins", "plugin.view", "See plugins", "عرض الإضافات"),
    ("plugins", "plugin.install", "Install and remove plugins", "تثبيت الإضافات وإزالتها"),
    ("plugins", "plugin.manage", "Configure plugins", "ضبط الإضافات"),
    # --- testing ---
    ("testing", "eval.view", "See evaluations", "عرض التقييمات"),
    ("testing", "eval.manage", "Manage evaluation suites", "إدارة مجموعات التقييم"),
    ("testing", "eval.run", "Run evaluations", "تشغيل التقييمات"),
    # --- bulk data ---
    ("api", "data.import", "Import data in bulk", "استيراد البيانات دفعةً واحدة"),
    ("api", "data.export", "Export data in bulk", "تصدير البيانات دفعةً واحدة"),
    # --- operator (multi-tenant installs) ---
    (
        "operator",
        "operator.tenants.view",
        "See every organisation of the install",
        "عرض جميع الجهات في المنصّة",
    ),
    (
        "operator",
        "operator.tenants.manage",
        "Create, suspend and delete organisations",
        "إنشاء الجهات وتعليقها وحذفها",
    ),
    ("operator", "operator.plans.manage", "Manage the install's plans", "إدارة باقات المنصّة"),
    ("operator", "operator.health.view", "See the install's health", "عرض سلامة المنصّة"),
)

#: Every permission, by id.
PERMISSIONS: dict[str, B] = {pid: B(en, ar) for _, pid, en, ar in _CATALOGUE}

#: The area each permission belongs to, for the role editor.
PERMISSION_AREAS: dict[str, str] = {pid: area for area, pid, _, _ in _CATALOGUE}

#: Permissions only the operator's own organisation can hold.
OPERATOR_PERMISSIONS: frozenset[str] = frozenset(p for p in PERMISSIONS if p.startswith("operator."))

#: Permissions every member holds, whatever their role.
SELF_PERMISSIONS: frozenset[str] = frozenset({"profile.self", "dashboard.view"})
