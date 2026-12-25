"""Every page of the admin web app, with its path, permission and title in English and Arabic.

A page's permission decides whether it appears in the navigation and whether
it opens; every action on it is checked again by the API. Each page is one
option (``ui.page.<id>``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from kazsocial.kernel.i18n import Bilingual as B


class PageAccess(StrEnum):
    MEMBER = "member"  # a member of the organisation, holding the page's permission
    SIGNED_IN = "signed_in"  # anyone signed in (choosing an organisation, accepting an invitation)
    PUBLIC = "public"  # nobody needs to be signed in


class Section(StrEnum):
    """Where a page sits in the navigation."""

    HOME = "home"
    PUBLISHING = "publishing"
    AUDIENCE = "audience"
    INTELLIGENCE = "intelligence"
    GOVERNANCE = "governance"
    ORGANISATION = "organisation"
    SETTINGS = "settings"
    OPERATIONS = "operations"
    ACCOUNT = "account"
    SIGN_IN = "sign_in"
    OPERATOR = "operator"


@dataclass(frozen=True, slots=True)
class Page:
    id: str
    path: str
    permission: str | None
    title: B
    section: Section
    access: PageAccess = PageAccess.MEMBER

    @property
    def option_id(self) -> str:
        return f"ui.page.{self.id}"


S = Section
P = Page
_SIGNED_IN, _PUBLIC = PageAccess.SIGNED_IN, PageAccess.PUBLIC


class Pages:
    """Every page, by id."""

    # --- home and publishing ---
    dashboard = P("dashboard", "/", "dashboard.view", B("Dashboard", "لوحة المتابعة"), S.HOME)
    search = P("search", "/search", "dashboard.view", B("Search", "البحث"), S.HOME)
    compose = P("compose", "/compose", "draft.create", B("Compose", "كتابة منشور"), S.PUBLISHING)
    drafts = P("drafts", "/drafts", "draft.view", B("Drafts", "المسودات"), S.PUBLISHING)
    draft = P("draft", "/drafts/{draft_id}", "draft.view", B("Draft", "المسودة"), S.PUBLISHING)
    calendar = P(
        "calendar", "/calendar", "schedule.view", B("Content calendar", "تقويم المحتوى"), S.PUBLISHING
    )
    approvals = P(
        "approvals", "/approvals", "approval.view", B("Approvals queue", "قائمة الاعتمادات"), S.PUBLISHING
    )
    approval = P(
        "approval",
        "/approvals/{request_id}",
        "approval.view",
        B("Approval request", "طلب الاعتماد"),
        S.PUBLISHING,
    )
    published = P(
        "published", "/published", "post.view", B("Published posts", "المنشورات الصادرة"), S.PUBLISHING
    )
    campaigns = P("campaigns", "/campaigns", "campaign.view", B("Campaigns", "الحملات"), S.PUBLISHING)
    campaign = P(
        "campaign", "/campaigns/{campaign_id}", "campaign.view", B("Campaign", "الحملة"), S.PUBLISHING
    )
    media_library = P(
        "media_library", "/media", "media.view", B("Media library", "مكتبة الوسائط"), S.PUBLISHING
    )
    # --- audience and conversations ---
    inbox = P("inbox", "/inbox", "mention.view", B("Inbox", "صندوق الوارد"), S.AUDIENCE)
    conversation = P(
        "conversation", "/inbox/{conversation_id}", "mention.view", B("Conversation", "المحادثة"), S.AUDIENCE
    )
    audience = P("audience", "/audience", "audience.view", B("Audience", "الجمهور"), S.AUDIENCE)
    person = P(
        "person", "/audience/{person_id}", "audience.view", B("Person profile", "ملف الشخص"), S.AUDIENCE
    )
    monitors = P("monitors", "/monitors", "monitor.view", B("Monitors", "قواعد الرصد"), S.AUDIENCE)
    lists = P("lists", "/x-lists", "list.view", B("X lists", "قوائم إكس"), S.AUDIENCE)
    communities = P(
        "communities",
        "/communities",
        "community.view",
        B("Communities and Spaces", "المجتمعات والمساحات الصوتية"),
        S.AUDIENCE,
    )
    analytics = P("analytics", "/analytics", "analytics.view", B("Analytics", "التحليلات"), S.AUDIENCE)
    reports = P("reports", "/reports", "report.view", B("Reports", "التقارير"), S.AUDIENCE)
    # --- intelligence ---
    memory = P("memory", "/memory", "memory.view", B("Memory", "الذاكرة"), S.INTELLIGENCE)
    knowledge = P("knowledge", "/knowledge", "knowledge.view", B("Knowledge", "المعرفة"), S.INTELLIGENCE)
    approved_answers = P(
        "approved_answers",
        "/knowledge/approved-answers",
        "knowledge.view",
        B("Approved answers", "الإجابات المعتمدة"),
        S.INTELLIGENCE,
    )
    personas = P(
        "personas",
        "/behaviour/personas",
        "behaviour.view",
        B("Personas and voice", "الشخصيات والنبرة"),
        S.INTELLIGENCE,
    )
    stances = P(
        "stances",
        "/behaviour/stances",
        "behaviour.view",
        B("Stances and subjects", "المواقف والمواضيع"),
        S.INTELLIGENCE,
    )
    templates = P(
        "templates",
        "/behaviour/templates",
        "behaviour.view",
        B("Response templates", "قوالب الردود"),
        S.INTELLIGENCE,
    )
    behaviour_rules = P(
        "behaviour_rules",
        "/behaviour/rules",
        "behaviour.view",
        B("Escalation, quiet hours and blackouts", "التصعيد وفترات الهدوء وحظر النشر"),
        S.INTELLIGENCE,
    )
    moderation = P("moderation", "/moderation", "moderation.view", B("Moderation", "الإشراف"), S.INTELLIGENCE)
    models = P("models", "/models", "model.view", B("Models", "النماذج"), S.INTELLIGENCE)
    budgets = P(
        "budgets", "/models/budgets", "model.view", B("Model budgets", "ميزانيات النماذج"), S.INTELLIGENCE
    )
    agent_runs = P(
        "agent_runs", "/agent/runs", "agent.view", B("Agent runs", "تشغيلات الوكيل"), S.INTELLIGENCE
    )
    agent_run = P(
        "agent_run", "/agent/runs/{run_id}", "agent.view", B("Agent run", "تشغيل الوكيل"), S.INTELLIGENCE
    )
    prompts = P("prompts", "/agent/prompts", "prompt.view", B("Prompts", "الموجّهات"), S.INTELLIGENCE)
    tool_policies = P(
        "tool_policies", "/agent/tools", "agent.view", B("Tool policies", "سياسات الأدوات"), S.INTELLIGENCE
    )
    evals = P("evals", "/evals", "eval.view", B("Evaluations", "التقييمات"), S.INTELLIGENCE)
    mcp_servers = P(
        "mcp_servers", "/agent/mcp-servers", "agent.view", B("MCP servers", "خوادم MCP"), S.INTELLIGENCE
    )
    knowledge_sources = P(
        "knowledge_sources", "/knowledge/sources", "knowledge.view", B("Knowledge sources", "مصادر المعرفة"),
        S.INTELLIGENCE,
    )
    memory_duplicates = P(
        "memory_duplicates",
        "/memory/duplicates",
        "memory.view",
        B("Possible duplicates", "التكرارات المحتملة"),
        S.INTELLIGENCE,
    )
    engagement_rules = P(
        "engagement_rules", "/behaviour/engagement", "behaviour.view",
        B("Engagement rules and posting caps", "قواعد التفاعل وحدود النشر"), S.INTELLIGENCE,
    )
    escalations = P(
        "escalations", "/inbox/escalations", "escalation.view", B("Escalations", "حالات التصعيد"), S.AUDIENCE
    )
    # --- governance ---
    stop_all = P(
        "stop_all", "/stop-all", "kill_switch.view", B("Stop-all panel", "لوحة الإيقاف الشامل"), S.GOVERNANCE
    )
    crisis_modes = P(
        "crisis_modes",
        "/governance/crisis",
        "behaviour.view",
        B("Crisis modes", "أوضاع الأزمات"),
        S.GOVERNANCE,
    )
    approval_policies = P(
        "approval_policies",
        "/governance/approval-policies",
        "approval.view",
        B("Approval policies", "سياسات الاعتماد"),
        S.GOVERNANCE,
    )
    audit_log = P(
        "audit_log", "/governance/audit-log", "audit.view", B("Audit log", "سجل التدقيق"), S.GOVERNANCE
    )
    privacy = P("privacy", "/privacy", "privacy.view", B("Privacy centre", "مركز الخصوصية"), S.GOVERNANCE)
    privacy_requests = P(
        "privacy_requests",
        "/privacy/requests",
        "privacy.view",
        B("Data subject requests", "طلبات أصحاب البيانات"),
        S.GOVERNANCE,
    )
    retention = P(
        "retention", "/privacy/retention", "privacy.view", B("Retention", "الاحتفاظ بالبيانات"), S.GOVERNANCE
    )
    legal_holds = P(
        "legal_holds",
        "/privacy/legal-holds",
        "privacy.view",
        B("Legal holds", "التحفّظات القانونية"),
        S.GOVERNANCE,
    )
    consents = P(
        "consents", "/privacy/consents", "privacy.view", B("Consent records", "سجلات الموافقة"), S.GOVERNANCE
    )
    processing_records = P(
        "processing_records",
        "/privacy/processing",
        "privacy.view",
        B("Record of processing", "سجل أنشطة المعالجة"),
        S.GOVERNANCE,
    )
    network_compliance = P(
        "network_compliance",
        "/governance/network-compliance",
        "compliance.view",
        B("Network compliance", "الامتثال لقواعد المنصة"),
        S.GOVERNANCE,
    )
    access_reviews = P(
        "access_reviews",
        "/governance/access-reviews",
        "access_review.manage",
        B("Access reviews", "مراجعات الصلاحيات"),
        S.GOVERNANCE,
    )
    elevations = P(
        "elevations",
        "/governance/elevations",
        "role.view",
        B("Temporary elevated access", "الصلاحيات المرفوعة مؤقتًا"),
        S.GOVERNANCE,
    )
    separation_rules = P(
        "separation_rules",
        "/governance/separation-of-duties",
        "role.view",
        B("Separation of duties", "الفصل بين المهام"),
        S.GOVERNANCE,
    )
    breaches = P(
        "breaches",
        "/privacy/breaches",
        "privacy.view",
        B("Data breach register", "سجل حوادث خرق البيانات"),
        S.GOVERNANCE,
    )
    # --- organisation ---
    members = P("members", "/members", "member.view", B("Members", "الأعضاء"), S.ORGANISATION)
    member = P("member", "/members/{member_id}", "member.view", B("Member", "العضو"), S.ORGANISATION)
    invitations = P(
        "invitations", "/members/invitations", "member.view", B("Invitations", "الدعوات"), S.ORGANISATION
    )
    roles = P("roles", "/roles", "role.view", B("Roles", "الأدوار"), S.ORGANISATION)
    org_structure = P(
        "org_structure",
        "/organisation/structure",
        "org_unit.view",
        B("Organisation structure", "الهيكل التنظيمي"),
        S.ORGANISATION,
    )
    workspaces = P(
        "workspaces", "/workspaces", "workspace.view", B("Workspaces", "مساحات العمل"), S.ORGANISATION
    )
    network_accounts = P(
        "network_accounts",
        "/network-accounts",
        "network_account.view",
        B("Connected accounts", "الحسابات المتصلة"),
        S.ORGANISATION,
    )
    network_account = P(
        "network_account",
        "/network-accounts/{account_id}",
        "network_account.view",
        B("Connected account", "حساب متصل"),
        S.ORGANISATION,
    )
    network_quota = P(
        "network_quota",
        "/network-accounts/quota",
        "quota.view",
        B("Network plan and quota", "باقة المنصة وحصتها"),
        S.ORGANISATION,
    )
    network_apps = P(
        "network_apps",
        "/network-accounts/apps",
        "network_app.view",
        B("Network developer apps", "تطبيقات المطوّرين على المنصة"),
        S.ORGANISATION,
    )
    channels = P("channels", "/channels", "channel.view", B("Chat apps", "تطبيقات المحادثة"), S.ORGANISATION)
    notification_rules = P(
        "notification_rules",
        "/notifications/rules",
        "notification.view",
        B("Notification rules", "قواعد الإشعارات"),
        S.ORGANISATION,
    )
    # --- settings ---
    settings = P("settings", "/settings", "settings.view", B("Settings", "الإعدادات"), S.SETTINGS)
    workspace_settings = P(
        "workspace_settings",
        "/workspaces/{workspace_id}/settings",
        "settings.view",
        B("Workspace settings", "إعدادات مساحة العمل"),
        S.SETTINGS,
    )
    branding = P(
        "branding", "/settings/branding", "tenant.manage", B("Branding", "الهوية البصرية"), S.SETTINGS
    )
    domains = P(
        "domains", "/settings/domains", "tenant.view", B("Verified domains", "النطاقات الموثّقة"), S.SETTINGS
    )
    sign_in_security = P(
        "sign_in_security",
        "/settings/security",
        "security_policy.view",
        B("Sign-in and security", "الدخول والأمان"),
        S.SETTINGS,
    )
    sso = P(
        "sso",
        "/settings/sso",
        "sso.manage",
        B("Single sign-on and directories", "الدخول الموحّد والأدلة"),
        S.SETTINGS,
    )
    api_keys = P(
        "api_keys", "/settings/api-keys", "api_key.view", B("API keys", "مفاتيح الواجهة البرمجية"), S.SETTINGS
    )
    service_accounts = P(
        "service_accounts",
        "/settings/service-accounts",
        "service_account.manage",
        B("Service accounts", "حسابات الخدمة"),
        S.SETTINGS,
    )
    oauth_apps = P(
        "oauth_apps",
        "/settings/apps",
        "oauth_app.manage",
        B("Connected apps", "التطبيقات المرتبطة"),
        S.SETTINGS,
    )
    webhooks = P("webhooks", "/settings/webhooks", "webhook.view", B("Webhooks", "خطافات الويب"), S.SETTINGS)
    plugins = P("plugins", "/settings/plugins", "plugin.view", B("Plugins", "الإضافات"), S.SETTINGS)
    feature_flags = P(
        "feature_flags", "/settings/features", "settings.view", B("Features", "الميزات"), S.SETTINGS
    )
    calendars = P(
        "calendars",
        "/settings/calendars",
        "schedule.view",
        B("Calendars and holidays", "التقاويم والعطل"),
        S.SETTINGS,
    )
    billing = P(
        "billing", "/settings/billing", "billing.view", B("Plan and usage", "الباقة والاستخدام"), S.SETTINGS
    )
    data_transfer = P(
        "data_transfer",
        "/settings/data",
        "data.export",
        B("Import and export", "الاستيراد والتصدير"),
        S.SETTINGS,
    )
    onboarding = P("onboarding", "/onboarding", "tenant.manage", B("Getting started", "البدء"), S.SETTINGS)
    # --- operations ---
    health = P("health", "/operations/health", "health.view", B("Health", "سلامة النظام"), S.OPERATIONS)
    alerts = P("alerts", "/operations/alerts", "alert.view", B("Alerts", "التنبيهات"), S.OPERATIONS)
    jobs = P("jobs", "/operations/jobs", "job.view", B("Background jobs", "المهام الخلفية"), S.OPERATIONS)
    outcomes = P(
        "outcomes",
        "/operations/outcomes",
        "effect.view",
        B("Unknown outcomes", "النتائج غير المعروفة"),
        S.OPERATIONS,
    )
    outbox = P(
        "outbox", "/operations/outbox", "channel.view", B("Chat outbox", "صندوق صادر المحادثات"), S.OPERATIONS
    )
    security_events = P(
        "security_events",
        "/operations/security-events",
        "security.view",
        B("Security events", "الأحداث الأمنية"),
        S.OPERATIONS,
    )
    siem = P(
        "siem",
        "/operations/siem",
        "security.view",
        B("Forwarding to the SIEM", "إرسال الأحداث إلى نظام SIEM"),
        S.OPERATIONS,
    )
    backups = P(
        "backups",
        "/operations/backups",
        "backup.view",
        B("Backups and restore drills", "النسخ الاحتياطية وتجارب الاستعادة"),
        S.OPERATIONS,
    )
    secrets = P("secrets", "/operations/secrets", "secret.view", B("Secrets", "الأسرار"), S.OPERATIONS)
    events = P("events", "/operations/events", "event.view", B("Events", "الأحداث"), S.OPERATIONS)
    options = P(
        "options",
        "/operations/options",
        "settings.view",
        B("Options catalogue", "فهرس الخيارات"),
        S.OPERATIONS,
    )
    # --- the signed-in person ---
    my_profile = P("my_profile", "/me", "profile.self", B("My profile", "ملفي"), S.ACCOUNT)
    my_preferences = P(
        "my_preferences", "/me/preferences", "profile.self", B("Preferences", "التفضيلات"), S.ACCOUNT
    )
    my_security = P(
        "my_security", "/me/security", "profile.self", B("Sign-in and devices", "الدخول والأجهزة"), S.ACCOUNT
    )
    my_chat_apps = P(
        "my_chat_apps",
        "/me/chat-apps",
        "profile.self",
        B("My chat apps", "تطبيقات المحادثة الخاصة بي"),
        S.ACCOUNT,
    )
    my_notifications = P(
        "my_notifications", "/me/notifications", "profile.self", B("Notifications", "الإشعارات"), S.ACCOUNT
    )
    my_away = P("my_away", "/me/away", "profile.self", B("Out of office", "الغياب والتفويض"), S.ACCOUNT)
    my_api_keys = P(
        "my_api_keys",
        "/me/api-keys",
        "api_key.own",
        B("My API keys", "مفاتيح الواجهة البرمجية الخاصة بي"),
        S.ACCOUNT,
    )
    my_data = P("my_data", "/me/data", "profile.self", B("My data", "بياناتي"), S.ACCOUNT)
    # --- signing in (no organisation yet) ---
    sign_in = P("sign_in", "/sign-in", None, B("Sign in", "تسجيل الدخول"), S.SIGN_IN, _PUBLIC)
    sign_up = P("sign_up", "/sign-up", None, B("Sign up", "إنشاء حساب"), S.SIGN_IN, _PUBLIC)
    two_step = P(
        "two_step", "/sign-in/two-step", None, B("Two-step sign-in", "التحقق بخطوتين"), S.SIGN_IN, _PUBLIC
    )
    forgot_password = P(
        "forgot_password",
        "/sign-in/forgot",
        None,
        B("Forgot password", "نسيت كلمة المرور"),
        S.SIGN_IN,
        _PUBLIC,
    )
    reset_password = P(
        "reset_password",
        "/reset-password",
        None,
        B("Set a new password", "تعيين كلمة مرور جديدة"),
        S.SIGN_IN,
        _PUBLIC,
    )
    verify_email = P(
        "verify_email",
        "/verify-email",
        None,
        B("Confirm your email", "تأكيد بريدك الإلكتروني"),
        S.SIGN_IN,
        _PUBLIC,
    )
    emergency_access = P(
        "emergency_access",
        "/emergency-access",
        None,
        B("Emergency access", "الوصول الطارئ"),
        S.SIGN_IN,
        _PUBLIC,
    )
    choose_organisation = P(
        "choose_organisation",
        "/organisations",
        None,
        B("Choose an organisation", "اختيار جهة"),
        S.SIGN_IN,
        _SIGNED_IN,
    )
    invitation = P("invitation", "/accept-invitation", None, B("Invitation", "الدعوة"), S.SIGN_IN, _SIGNED_IN)
    oauth_consent = P(
        "oauth_consent", "/oauth/consent", None, B("Allow an app", "السماح لتطبيق"), S.SIGN_IN, _SIGNED_IN
    )
    device_code = P(
        "device_code", "/device", None, B("Sign in a device", "تسجيل دخول جهاز"), S.SIGN_IN, _SIGNED_IN
    )
    approval_link = P(
        "approval_link",
        "/decide/{token}",
        None,
        B("Decide from email", "البتّ من البريد"),
        S.SIGN_IN,
        _SIGNED_IN,
    )
    accessibility_statement = P(
        "accessibility_statement",
        "/accessibility",
        None,
        B("Accessibility statement", "بيان إمكانية الوصول"),
        S.SIGN_IN,
        _PUBLIC,
    )
    not_found = P("not_found", "/404", None, B("Page not found", "الصفحة غير موجودة"), S.SIGN_IN, _PUBLIC)
    forbidden = P("forbidden", "/403", None, B("Not allowed", "غير مسموح"), S.SIGN_IN, _SIGNED_IN)
    # --- install operator ---
    operator_tenants = P(
        "operator_tenants",
        "/operator/organisations",
        "operator.tenants.view",
        B("Organisations of the install", "جهات المنصّة"),
        S.OPERATOR,
    )
    operator_plans = P(
        "operator_plans", "/operator/plans", "operator.plans.manage", B("Plans", "الباقات"), S.OPERATOR
    )
    operator_health = P(
        "operator_health",
        "/operator/health",
        "operator.health.view",
        B("Install health", "سلامة المنصّة"),
        S.OPERATOR,
    )


#: Every page, in navigation order.
PAGES: tuple[Page, ...] = tuple(v for v in vars(Pages).values() if isinstance(v, Page))
