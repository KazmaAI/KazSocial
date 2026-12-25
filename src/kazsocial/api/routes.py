"""The route table of the REST API: every resource's routes, and the routes that are not resources.

:data:`ROUTES` is built once, at import, from :data:`kazsocial.api.resources.RESOURCES`
and :data:`EXTRA_ROUTES`. A web framework mounts it; nothing here imports one.
"""

from __future__ import annotations

import re

from kazsocial.api.contract import BASE_PATH, HttpMethod, RateClass, Route, RouteAuth
from kazsocial.api.groups import GROUPS_BY_KEY
from kazsocial.api.resources import RESOURCES, Resource
from kazsocial.kernel.i18n import Bilingual as B

GET, POST, PUT, PATCH, DELETE = (
    HttpMethod.GET,
    HttpMethod.POST,
    HttpMethod.PUT,
    HttpMethod.PATCH,
    HttpMethod.DELETE,
)


def _operation_id(method: HttpMethod, path: str) -> str:
    words = re.sub(r"[{}]", "", path.removeprefix(BASE_PATH)).replace("-", "_").strip("/").replace("/", "_")
    return f"{method.value.lower()}_{words or 'root'}"


def _route(
    method: HttpMethod,
    path: str,
    permission: str | None,
    group: str,
    summary: B,
    *,
    auth: RouteAuth = RouteAuth.MEMBER,
    table: str | None = None,
    paginated: bool = False,
    rate: RateClass | None = None,
) -> Route:
    full = f"{BASE_PATH}/{path}".rstrip("/")
    if rate is None:
        rate = RateClass.READ if method is GET else RateClass.WRITE
    return Route(
        method,
        full,
        permission,
        GROUPS_BY_KEY[group].option_id,
        summary,
        auth,
        table,
        paginated,
        rate,
        _operation_id(method, full),
    )


def _resource_routes(res: Resource) -> list[Route]:
    out: list[Route] = []
    item = f"{res.path}/{{id}}"
    standard = {
        "L": (GET, res.path, res.view, B(f"List {res.en_plural}", f"قائمة {res.ar_plural}"), True),
        "C": (POST, res.path, res.create or res.write, B(f"Create {res.en}", f"إنشاء {res.ar}"), False),
        "G": (GET, res.path if res.singleton else item, res.view, B(f"Get {res.en}", f"عرض {res.ar}"), False),
        "U": (
            PATCH,
            res.path if res.singleton else item,
            res.write,
            B(f"Update {res.en}", f"تعديل {res.ar}"),
            False,
        ),
        "D": (DELETE, item, res.delete or res.write, B(f"Delete {res.en}", f"حذف {res.ar}"), False),
    }
    for op in res.ops:
        method, path, permission, summary, paginated = standard[op]
        out.append(_route(method, path, permission, res.group, summary, table=res.table, paginated=paginated))
    for act in res.actions:
        base = item if act.item and not res.singleton else res.path
        path = f"{base}/{act.suffix}" if act.suffix else base
        out.append(
            _route(
                act.method,
                path,
                act.permission,
                res.group,
                act.summary,
                auth=act.auth,
                table=res.table,
                rate=act.rate,
            )
        )
    return out


def _x(
    method: HttpMethod,
    path: str,
    permission: str | None,
    group: str,
    en: str,
    ar: str,
    *,
    auth: RouteAuth = RouteAuth.MEMBER,
    rate: RateClass | None = None,
    paginated: bool = False,
) -> Route:
    return _route(method, path, permission, group, B(en, ar), auth=auth, rate=rate, paginated=paginated)


PUBLIC, USER, WEBHOOK, SCIM, CLIENT = (
    RouteAuth.PUBLIC,
    RouteAuth.USER,
    RouteAuth.WEBHOOK,
    RouteAuth.SCIM,
    RouteAuth.OAUTH_CLIENT,
)
AUTH = RateClass.AUTH

#: Routes that are not resources: sign-in, OAuth, SCIM, incoming webhooks, bulk data, search and metadata.
EXTRA_ROUTES: tuple[Route, ...] = (
    # --- sign-in and sign-out (before an organisation is bound) ---
    _x(
        POST,
        "auth/discover",
        None,
        "auth",
        "Which sign-in methods an address may use",
        "طرق الدخول المتاحة لعنوان بريد",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(POST, "auth/sign-up", None, "auth", "Create an account", "إنشاء حساب", auth=PUBLIC, rate=AUTH),
    _x(
        POST,
        "auth/verify-email",
        None,
        "auth",
        "Confirm an email address",
        "تأكيد عنوان البريد",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/password",
        None,
        "auth",
        "Sign in with a password",
        "الدخول بكلمة المرور",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/magic-link",
        None,
        "auth",
        "Send a sign-in link",
        "إرسال رابط دخول",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/magic-link/redeem",
        None,
        "auth",
        "Sign in from a link",
        "الدخول من رابط",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(POST, "auth/code", None, "auth", "Send a sign-in code", "إرسال رمز دخول", auth=PUBLIC, rate=AUTH),
    _x(POST, "auth/code/verify", None, "auth", "Sign in with a code", "الدخول برمز", auth=PUBLIC, rate=AUTH),
    _x(
        POST,
        "auth/passkey/options",
        None,
        "auth",
        "Start signing in with a passkey",
        "بدء الدخول بمفتاح مرور",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/passkey",
        None,
        "auth",
        "Sign in with a passkey",
        "الدخول بمفتاح مرور",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/second-factor",
        None,
        "auth",
        "Answer the second step",
        "إكمال الخطوة الثانية",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        GET,
        "auth/sso/{connection_id}/start",
        None,
        "auth",
        "Start single sign-on",
        "بدء الدخول الموحّد",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        GET,
        "auth/sso/{connection_id}/callback",
        None,
        "auth",
        "Single sign-on callback",
        "استدعاء عودة الدخول الموحّد",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/sso/{connection_id}/callback",
        None,
        "auth",
        "Single sign-on callback (form post)",
        "استدعاء عودة الدخول الموحّد (إرسال نموذج)",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        GET,
        "auth/sso/{connection_id}/poll",
        None,
        "auth",
        "Wait for an approval in the identity app",
        "انتظار الموافقة في تطبيق الهوية",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/sso/{connection_id}/logout",
        None,
        "auth",
        "Sign-out from the identity provider",
        "الخروج المبلَّغ من مزوّد الهوية",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/directory/{connection_id}",
        None,
        "auth",
        "Sign in with a directory account",
        "الدخول بحساب الدليل",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/password/forgot",
        None,
        "auth",
        "Send a password reset link",
        "إرسال رابط إعادة تعيين كلمة المرور",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/password/reset",
        None,
        "auth",
        "Set a new password from a link",
        "تعيين كلمة مرور جديدة من رابط",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/human-check",
        None,
        "auth",
        "Get a human check",
        "الحصول على تحقق بشري",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/switch-organisation",
        None,
        "auth",
        "Switch to another organisation",
        "الانتقال إلى جهة أخرى",
        auth=USER,
        rate=AUTH,
    ),
    _x(POST, "auth/sign-out", None, "auth", "Sign out", "تسجيل الخروج", auth=USER),
    _x(
        GET,
        "x-accounts/callback",
        None,
        "x",
        "Finish signing in with X",
        "إتمام تسجيل الدخول عبر إكس",
        auth=USER,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/emergency-access",
        None,
        "auth",
        "Open emergency access",
        "فتح الوصول الطارئ",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/emergency-access/close",
        "break_glass.use",
        "auth",
        "Close emergency access",
        "إغلاق الوصول الطارئ",
    ),
    _x(
        POST,
        "auth/impersonate",
        "member.impersonate",
        "auth",
        "Act as a member",
        "التصرّف بصفة عضو",
        rate=AUTH,
    ),
    _x(
        POST,
        "auth/impersonate/end",
        None,
        "auth",
        "Stop acting as a member",
        "إنهاء التصرّف بصفة عضو",
        auth=USER,
    ),
    # --- OAuth 2.0 for third-party apps ---
    _x(GET, "oauth/authorize", None, "oauth", "Authorisation request", "طلب التفويض", auth=USER, rate=AUTH),
    _x(
        POST,
        "oauth/consent",
        None,
        "oauth",
        "Grant an app access",
        "منح تطبيق صلاحية الوصول",
        auth=USER,
        rate=AUTH,
    ),
    _x(POST, "oauth/token", None, "oauth", "Token endpoint", "نقطة إصدار الرموز", auth=CLIENT, rate=AUTH),
    _x(
        POST,
        "oauth/device",
        None,
        "oauth",
        "Start a device sign-in",
        "بدء الدخول من جهاز",
        auth=CLIENT,
        rate=AUTH,
    ),
    _x(
        POST,
        "oauth/device/approve",
        None,
        "oauth",
        "Approve a device code",
        "الموافقة على رمز جهاز",
        auth=USER,
        rate=AUTH,
    ),
    _x(POST, "oauth/introspect", None, "oauth", "Inspect a token", "فحص رمز", auth=CLIENT, rate=AUTH),
    _x(POST, "oauth/revoke", None, "oauth", "Revoke a token", "إبطال رمز", auth=CLIENT, rate=AUTH),
    _x(
        POST,
        "oauth/register",
        None,
        "oauth",
        "Register an app dynamically",
        "تسجيل تطبيق تلقائيًا",
        auth=PUBLIC,
        rate=AUTH,
    ),
    _x(
        GET,
        "oauth/metadata",
        None,
        "oauth",
        "Authorisation server metadata",
        "البيانات الوصفية لخادم التفويض",
        auth=PUBLIC,
    ),
    _x(GET, "oauth/jwks", None, "oauth", "Token signing keys", "مفاتيح توقيع الرموز", auth=PUBLIC),
    # --- SCIM 2.0 ---
    _x(
        GET,
        "scim/v2/ServiceProviderConfig",
        None,
        "scim",
        "SCIM service provider configuration",
        "إعدادات مزوّد خدمة SCIM",
        auth=SCIM,
    ),
    _x(GET, "scim/v2/ResourceTypes", None, "scim", "SCIM resource types", "أنواع موارد SCIM", auth=SCIM),
    _x(GET, "scim/v2/Schemas", None, "scim", "SCIM schemas", "مخططات SCIM", auth=SCIM),
    _x(GET, "scim/v2/Users", None, "scim", "List users", "قائمة المستخدمين", auth=SCIM),
    _x(POST, "scim/v2/Users", None, "scim", "Create a user", "إنشاء مستخدم", auth=SCIM),
    _x(GET, "scim/v2/Users/{id}", None, "scim", "Get a user", "عرض مستخدم", auth=SCIM),
    _x(PUT, "scim/v2/Users/{id}", None, "scim", "Replace a user", "استبدال مستخدم", auth=SCIM),
    _x(PATCH, "scim/v2/Users/{id}", None, "scim", "Change a user", "تعديل مستخدم", auth=SCIM),
    _x(DELETE, "scim/v2/Users/{id}", None, "scim", "Delete a user", "حذف مستخدم", auth=SCIM),
    _x(GET, "scim/v2/Groups", None, "scim", "List groups", "قائمة المجموعات", auth=SCIM),
    _x(POST, "scim/v2/Groups", None, "scim", "Create a group", "إنشاء مجموعة", auth=SCIM),
    _x(GET, "scim/v2/Groups/{id}", None, "scim", "Get a group", "عرض مجموعة", auth=SCIM),
    _x(PUT, "scim/v2/Groups/{id}", None, "scim", "Replace a group", "استبدال مجموعة", auth=SCIM),
    _x(PATCH, "scim/v2/Groups/{id}", None, "scim", "Change a group", "تعديل مجموعة", auth=SCIM),
    _x(DELETE, "scim/v2/Groups/{id}", None, "scim", "Delete a group", "حذف مجموعة", auth=SCIM),
    _x(POST, "scim/v2/Bulk", None, "scim", "Bulk changes", "تغييرات مجمّعة", auth=SCIM, rate=RateClass.BULK),
    # --- authorisation ---
    _x(GET, "permissions", "role.view", "authz", "The permission catalogue", "فهرس الصلاحيات"),
    _x(POST, "authz/check", "profile.self", "authz", "Check what you may do", "التحقق مما يُسمح لك به"),
    _x(POST, "authz/explain", "role.view", "authz", "Explain an access decision", "شرح قرار وصول"),
    _x(
        GET,
        "authz/four-eyes-rules",
        "role.view",
        "authz",
        "List four-eyes rules",
        "قائمة قواعد العينين الأربع",
    ),
    _x(
        PUT,
        "authz/four-eyes-rules",
        "role.manage",
        "authz",
        "Set four-eyes rules",
        "تعيين قواعد العينين الأربع",
    ),
    # Access reviews, elevations and separation rules are resources now (kazsocial.api.resources).
    # --- incoming webhooks (verified by their adapters, routed by the connection) ---
    _x(
        GET,
        "hooks/channels/{webhook_key}",
        None,
        "hooks",
        "Chat-app webhook check",
        "فحص خطاف تطبيق المحادثة",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    _x(
        POST,
        "hooks/channels/{webhook_key}",
        None,
        "hooks",
        "Chat-app webhook",
        "خطاف تطبيق المحادثة",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    _x(
        GET,
        "hooks/networks/{subscription_key}",
        None,
        "hooks",
        "Platform webhook challenge",
        "تحدّي خطاف المنصة",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    _x(
        POST,
        "hooks/networks/{subscription_key}",
        None,
        "hooks",
        "Platform webhook delivery",
        "تسليم خطاف المنصة",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    _x(
        POST,
        "hooks/notifications/{medium}",
        None,
        "hooks",
        "Delivery reports",
        "تقارير التسليم",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    _x(
        POST,
        "hooks/approvals/{bridge}",
        None,
        "hooks",
        "Decision from an outside approval system",
        "قرار من نظام اعتماد خارجي",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    _x(
        POST,
        "hooks/plugins/{plugin_key}",
        None,
        "hooks",
        "Plugin webhook",
        "خطاف إضافة",
        auth=WEBHOOK,
        rate=RateClass.WEBHOOK,
    ),
    # --- bulk data ---
    _x(POST, "imports", "data.import", "bulk", "Start an import", "بدء استيراد", rate=RateClass.BULK),
    _x(GET, "imports/{id}", "data.import", "bulk", "Follow an import", "متابعة استيراد"),
    _x(POST, "exports", "data.export", "bulk", "Start an export", "بدء تصدير", rate=RateClass.BULK),
    _x(GET, "exports/{id}", "data.export", "bulk", "Follow an export", "متابعة تصدير"),
    _x(GET, "operations/{id}", "profile.self", "bulk", "Follow a long-running request", "متابعة طلب طويل"),
    _x(
        POST,
        "batch",
        "profile.self",
        "bulk",
        "Several calls in one request",
        "عدة طلبات في طلب واحد",
        rate=RateClass.BULK,
    ),
    # --- search ---
    _x(
        GET,
        "search",
        "dashboard.view",
        "search",
        "Search across the organisation",
        "البحث في بيانات الجهة",
        paginated=True,
    ),
    # --- metadata and health ---
    _x(
        GET, "openapi.json", None, "meta", "The OpenAPI description", "وصف الواجهة بصيغة OpenAPI", auth=PUBLIC
    ),
    _x(POST, "graphql", "profile.self", "meta", "GraphQL endpoint", "نقطة GraphQL"),
    _x(POST, "mcp", "profile.self", "meta", "Model Context Protocol endpoint", "نقطة بروتوكول سياق النموذج"),
    _x(
        GET,
        "a2a/agent-card",
        None,
        "meta",
        "Agent card for other agents",
        "بطاقة الوكيل للوكلاء الآخرين",
        auth=PUBLIC,
    ),
    _x(POST, "a2a", "agent.run", "meta", "Agent-to-agent requests", "طلبات من وكيل إلى وكيل"),
    _x(GET, "health", None, "meta", "Is it alive", "هل الخدمة تعمل", auth=PUBLIC),
    _x(GET, "health/ready", None, "meta", "Is it ready", "هل الخدمة جاهزة", auth=PUBLIC),
    _x(
        GET,
        "i18n/{locale}",
        None,
        "meta",
        "The message catalogue in one language",
        "فهرس الرسائل بلغة واحدة",
        auth=PUBLIC,
    ),
    _x(
        GET,
        "options",
        "settings.view",
        "meta",
        "The catalogue of options and their status",
        "فهرس الخيارات وحالتها",
    ),
    _x(GET, "operator/health", "operator.health.view", "operator", "The install's health", "سلامة المنصّة"),
    # --- accounts on any network, and what the screens of an organisation still ask ---
    _x(GET, "network-accounts", "network_account.view", "conversations",
       "The connected accounts", "الحسابات المتصلة"),
    _x(POST, "networks/{network_id}/accounts/start", "network_account.connect", "conversations",
       "Open the network's sign-in page", "فتح صفحة دخول المنصة"),
    _x(POST, "networks/{network_id}/accounts/finish", "network_account.connect", "conversations",
       "Finish connecting an account", "إتمام ربط حساب"),
    _x(POST, "networks/{network_id}/accounts/keys", "network_account.connect", "conversations",
       "Connect an account with its keys", "ربط حساب بمفاتيحه"),
    _x(POST, "network-accounts/{account_id}/renew", "network_account.manage", "conversations",
       "Renew an account's access", "تجديد وصول حساب"),
    _x(POST, "network-accounts/{account_id}/disconnect", "network_account.manage", "conversations",
       "Disconnect an account", "فصل حساب"),
    _x(GET, "workspaces/{workspace_id}/contents", "workspace.delete", "tenancy",
       "What a workspace holds", "محتويات مساحة العمل"),
    _x(PATCH, "api-keys/{id}", "api_key.manage", "identity", "Change an API key", "تعديل مفتاح واجهة برمجية"),
    _x(PATCH, "me/api-keys/{id}", "api_key.own", "me",
       "Change a personal API key", "تعديل مفتاح واجهة برمجية شخصي"),
    _x(GET, "setup", "settings.view", "tenancy", "What is still to set up", "ما بقي من الإعداد"),
    _x(GET, "settings/definitions", "settings.view", "tenancy",
       "What each setting means", "معنى كل إعداد"),
    _x(POST, "moderation/try", "moderation.view", "moderation",
       "Try a text against the checks", "تجربة نص على الفحوص"),
    _x(POST, "privacy/consents/lookup", "privacy.view", "privacy",
       "One person's consents", "موافقات شخص واحد"),
)

#: Every route of the API.
ROUTES: tuple[Route, ...] = tuple(r for res in RESOURCES for r in _resource_routes(res)) + EXTRA_ROUTES
