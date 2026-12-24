"""The groups of the REST API; each group is one option (``api.v1.<key>``)."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual as B


@dataclass(frozen=True, slots=True)
class ApiGroup:
    key: str
    title: B

    @property
    def option_id(self) -> str:
        return f"api.v1.{self.key}"


class ApiGroups:
    """Every group of routes, by key."""

    auth = ApiGroup("auth", B("Sign-in and sign-out", "الدخول والخروج"))
    me = ApiGroup("me", B("Your own account", "حسابك الشخصي"))
    tenancy = ApiGroup("tenancy", B("Organisation, workspaces and members", "الجهة ومساحات العمل والأعضاء"))
    identity = ApiGroup(
        "identity", B("Single sign-on, keys and security policies", "الدخول الموحّد والمفاتيح وسياسات الأمان")
    )
    authz = ApiGroup("authz", B("Roles and permissions", "الأدوار والصلاحيات"))
    oauth = ApiGroup("oauth", B("OAuth 2.0 for third-party apps", "بروتوكول OAuth 2.0 للتطبيقات الخارجية"))
    scim = ApiGroup("scim", B("SCIM 2.0 provisioning", "تزويد المستخدمين عبر SCIM 2.0"))
    x = ApiGroup("x", B("X accounts, posts and conversations", "حسابات إكس ومنشوراتها ومحادثاتها"))
    conversations = ApiGroup(
        "conversations",
        B("Inbox and interactions on every network", "صندوق الوارد والتفاعلات على كل المنصات"),
    )
    behaviour = ApiGroup("behaviour", B("Personas, voice and rules", "الشخصيات والنبرة والقواعد"))
    approvals = ApiGroup(
        "approvals", B("Approvals and the stop-all switch", "الاعتمادات ومفتاح الإيقاف الشامل")
    )
    agent = ApiGroup("agent", B("Agent runs, tools and prompts", "تشغيلات الوكيل والأدوات والموجّهات"))
    memory = ApiGroup("memory", B("Audience and memory", "الجمهور والذاكرة"))
    knowledge = ApiGroup("knowledge", B("Knowledge", "المعرفة"))
    models = ApiGroup("models", B("Models and budgets", "النماذج والميزانيات"))
    moderation = ApiGroup("moderation", B("Moderation", "الإشراف"))
    channels = ApiGroup("channels", B("Chat apps", "تطبيقات المحادثة"))
    notifications = ApiGroup("notifications", B("Notifications", "الإشعارات"))
    scheduling = ApiGroup("scheduling", B("Schedules, calendars and campaigns", "الجداول والتقاويم والحملات"))
    jobs = ApiGroup("jobs", B("Background jobs", "المهام الخلفية"))
    effects = ApiGroup("effects", B("Outward actions", "الإجراءات الخارجية"))
    audit = ApiGroup("audit", B("Audit log", "سجل التدقيق"))
    privacy = ApiGroup("privacy", B("Privacy and retention", "الخصوصية والاحتفاظ بالبيانات"))
    security = ApiGroup(
        "security", B("Secrets, keys and security events", "الأسرار والمفاتيح والأحداث الأمنية")
    )
    events = ApiGroup("events", B("Events and webhooks", "الأحداث وخطافات الويب"))
    observability = ApiGroup("observability", B("Health and alerts", "السلامة والتنبيهات"))
    metering = ApiGroup("metering", B("Plan, usage and invoices", "الباقة والاستخدام والفواتير"))
    analytics = ApiGroup("analytics", B("Analytics and reports", "التحليلات والتقارير"))
    objects = ApiGroup("objects", B("Files", "الملفات"))
    plugins = ApiGroup("plugins", B("Plugins", "الإضافات"))
    testing = ApiGroup("testing", B("Evaluations", "التقييمات"))
    bulk = ApiGroup("bulk", B("Bulk import and export", "الاستيراد والتصدير دفعةً واحدة"))
    search = ApiGroup("search", B("Search across the organisation", "البحث في بيانات الجهة"))
    hooks = ApiGroup(
        "hooks",
        B(
            "Incoming webhooks from chat apps, X and other services",
            "خطافات الويب الواردة من تطبيقات المحادثة وإكس والخدمات الأخرى",
        ),
    )
    meta = ApiGroup("meta", B("API description, health and catalogues", "وصف الواجهة والسلامة والفهارس"))
    backups = ApiGroup("backups", B("Backups and restore drills", "النسخ الاحتياطية وتجارب الاستعادة"))
    operator = ApiGroup("operator", B("Install operator", "مشغّل المنصّة"))


#: Every group, in documentation order.
GROUPS: tuple[ApiGroup, ...] = tuple(v for v in vars(ApiGroups).values() if isinstance(v, ApiGroup))

#: Every group, by key.
GROUPS_BY_KEY: dict[str, ApiGroup] = {group.key: group for group in GROUPS}
