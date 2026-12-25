"""Observability: logs, traces, metrics, health probes, alerts and error tracking.

Logs are JSON lines, masked by key and by value before they are written.
Traces and metrics follow OpenTelemetry, and metrics can also be scraped in
Prometheus format. Every alert is declared once, in :data:`ALERT_CATALOGUE`,
in English and Arabic; nothing fires an alert that is not there.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.base import Port, tenantless


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class HealthState(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    FAILING = "failing"


class MetricKind(StrEnum):
    COUNTER = "counter"
    HISTOGRAM = "histogram"
    GAUGE = "gauge"


@dataclass(frozen=True, slots=True)
class AlertDefinition:
    id: str
    severity: Severity
    title: B
    #: What a person should do, in both languages.
    advice: B
    #: Whether it concerns the whole install (``True``) or one organisation.
    platform: bool = False


def _a(alert_id: str, severity: Severity, title: B, advice: B, *, platform: bool = False) -> AlertDefinition:
    return AlertDefinition(alert_id, severity, title, advice, platform)


_W, _C = Severity.WARNING, Severity.CRITICAL

#: Every alert KazSocial can fire. A new alert is added here first.
ALERT_CATALOGUE: dict[str, AlertDefinition] = {a.id: a for a in (
    _a("database.unreachable", _C,
       B("The database cannot be reached", "تعذّر الوصول إلى قاعدة البيانات"),
       B("Check the database server and the network.", "تحقق من خادم قاعدة البيانات ومن الشبكة."),
       platform=True),
    _a("database.replica_lagging", _W,
       B("A read replica is lagging", "نسخة القراءة متأخرة عن الأصل"),
       B("Reads go to the primary until it catches up.",
         "تُوجَّه القراءات إلى الخادم الرئيسي حتى تلحق النسخة."),
       platform=True),
    _a("database.pool_exhausted", _W,
       B("Database connections are exhausted", "نفدت اتصالات قاعدة البيانات"),
       B("Raise the pool size or add replicas.", "ارفع حجم مجمع الاتصالات أو أضف نسخًا."),
       platform=True),
    _a("migrations.pending", _W,
       B("Database migrations are waiting", "ترحيلات قاعدة البيانات بانتظار التطبيق"),
       B("Run the migrate step before starting new versions.", "شغّل خطوة الترحيل قبل تشغيل الإصدار الجديد."),
       platform=True),
    _a("jobs.backlog", _W,
       B("The job queue is falling behind", "قائمة المهام متأخرة"),
       B("Add workers or check for a stuck job.", "أضف عمّالًا أو ابحث عن مهمة عالقة."),
       platform=True),
    _a("jobs.no_worker", _C,
       B("No worker is taking jobs", "لا يوجد عامل يستلم المهام"),
       B("Start a worker process.", "شغّل عملية عامل."),
       platform=True),
    _a("jobs.dead_letters", _W,
       B("Jobs moved to dead letters", "نُقلت مهام إلى قائمة المهام المتعثرة"),
       B("Review them, then requeue or discard.", "راجعها ثم أعد جدولتها أو تجاهلها.")),
    _a("scheduler.no_leader", _C,
       B("No scheduler is running", "لا يعمل أي مُجدوِل"),
       B("Scheduled posts will not fire until one runs.", "لن تُنشر المنشورات المجدولة حتى يعمل مُجدوِل."),
       platform=True),
    _a("effects.unknown_outcomes", _W,
       B("Actions with an unknown outcome", "إجراءات نتيجتها غير معروفة"),
       B("Check each on the network or decide by hand; never retry blindly.",
         "تحقق من كل منها على الشبكة أو قرّر يدويًا، ولا تُعِد المحاولة دون تحقق.")),
    _a("outbox.backlog", _W,
       B("Events are waiting to be delivered", "أحداث بانتظار التسليم"),
       B("Check the event dispatcher.", "تحقق من موزّع الأحداث."),
       platform=True),
    _a("webhooks.endpoint_failing", _W,
       B("A webhook endpoint keeps failing", "نقطة استقبال خطاف ويب تفشل باستمرار"),
       B("Check the receiving system.", "تحقق من النظام المستقبِل.")),
    _a("webhooks.endpoint_disabled", _W,
       B("A webhook endpoint was disabled", "عُطّلت نقطة استقبال خطاف ويب"),
       B("Fix the receiver, then enable it again.", "أصلح المستقبِل ثم فعّله من جديد.")),
    _a("audit.chain_broken", _C,
       B("The audit log's chain is broken", "سلسلة سجل التدقيق مكسورة"),
       B("Treat it as tampering until shown otherwise.", "تعامل معها على أنها عبث حتى يثبت العكس.")),
    _a("audit.siem_failing", _W,
       B("Forwarding to the SIEM is failing", "إرسال السجلات إلى نظام SIEM يفشل"),
       B("Records are kept and sent once it recovers.", "تُحفظ السجلات وتُرسل عند عودته.")),
    _a("secrets.vault_unreachable", _C,
       B("The vault cannot be reached", "تعذّر الوصول إلى خزنة الأسرار"),
       B("Nothing that needs a secret can run.", "لا يمكن تنفيذ أي عملية تحتاج إلى سر."),
       platform=True),
    _a("secrets.rotation_due", _W,
       B("A secret is due for rotation", "حان موعد تدوير سر"),
       B("Rotate it from the vault page.", "دوّره من صفحة الخزنة.")),
    _a("keys.rotation_due", _W,
       B("An encryption key is due for rotation", "حان موعد تدوير مفتاح تشفير"),
       B("Rotate it; old data is re-wrapped in the background.",
         "دوّره، وسيُعاد تغليف البيانات القديمة في الخلفية.")),
    _a("security.sign_in_attack", _C,
       B("Many failed sign-ins", "محاولات دخول فاشلة كثيرة"),
       B("Check the source addresses; consider an IP allowlist.",
         "افحص عناوين المصدر وفكّر في قائمة عناوين مسموحة.")),
    _a("security.ssrf_blocked", _W,
       B("A request to a private address was blocked", "حُجب طلب إلى عنوان داخلي"),
       B("Check which setting or input named that address.",
         "تحقق من الإعداد أو المُدخل الذي حدّد هذا العنوان.")),
    _a("objects.malware_found", _C,
       B("An upload holds malware", "ملف مرفوع يحتوي على برمجية خبيثة"),
       B("The file was quarantined; review who uploaded it.", "عُزل الملف؛ راجع من رفعه.")),
    _a("objects.scanner_down", _W,
       B("The malware scanner is down", "ماسح البرمجيات الخبيثة متوقف"),
       B("Uploads wait until it returns.", "تنتظر الملفات المرفوعة حتى يعود."),
       platform=True),
    _a("objects.store_unreachable", _C,
       B("The file store cannot be reached", "تعذّر الوصول إلى مخزن الملفات"),
       B("Check the object store and its credentials.", "تحقق من مخزن الكائنات وبيانات اعتماده."),
       platform=True),
    _a("cache.unreachable", _W,
       B("The cache cannot be reached", "تعذّر الوصول إلى ذاكرة التخزين المؤقت"),
       B("KazSocial runs slower without it.", "يعمل KazSocial بشكل أبطأ دونها."),
       platform=True),
    _a("backup.failed", _C,
       B("A backup failed", "فشل نسخ احتياطي"),
       B("Run it again and check the backup target.", "أعد تشغيله وتحقق من وجهة النسخ."),
       platform=True),
    _a("backup.stale", _W,
       B("No recent backup", "لا توجد نسخة احتياطية حديثة"),
       B("Check the backup schedule.", "تحقق من جدول النسخ الاحتياطي."),
       platform=True),
    _a("restore_drill.failed", _C,
       B("The restore drill failed", "فشل تمرين الاستعادة"),
       B("Backups may not restore; fix this first.", "قد لا تُستعاد النسخ؛ عالج هذا أولًا."),
       platform=True),
    _a("privacy.dsr_due", _W,
       B("A data subject request is near its deadline", "طلب صاحب بيانات يقترب من موعده النهائي"),
       B("Complete or extend it as the law allows.", "أنجزه أو مدّد مهلته بما يسمح به القانون.")),
    _a("privacy.retention_failed", _W,
       B("A retention sweep failed", "فشلت عملية تطبيق قواعد الاحتفاظ"),
       B("Data past its retention is still stored.", "ما زالت بيانات تجاوزت مدة احتفاظها مخزنة.")),
    _a("privacy.network_compliance_failed", _W,
       B("Applying network deletions failed", "فشل تطبيق عمليات الحذف من المنصة"),
       B("Deleted posts and users may still be stored.", "قد تبقى منشورات ومستخدمون محذوفون مخزنين.")),
    _a("metering.quota_near_limit", _W,
       B("A quota is near its limit", "حصة تقترب من حدها"),
       B("Raise the plan or slow down.", "ارفع الباقة أو خفّف الاستخدام.")),
    _a("metering.quota_exhausted", _C,
       B("A quota is exhausted", "نفدت حصة"),
       B("Actions under it are refused until the period resets.",
         "تُرفض الإجراءات التابعة لها حتى تتجدد الفترة.")),
    _a("metering.billing_sync_failed", _W,
       B("Billing sync failed", "فشلت مزامنة الفوترة"),
       B("Usage is kept and sent again later.", "يُحفظ الاستخدام ويُرسل لاحقًا."),
       platform=True),
    _a("config.invalid", _C,
       B("The configuration is invalid", "الإعدادات غير صالحة"),
       B("Fix the reported settings and reload.", "أصلح الإعدادات المذكورة ثم أعد التحميل."),
       platform=True),
    _a("plugins.incompatible", _W,
       B("A plugin is not compatible", "إضافة غير متوافقة"),
       B("It stays disabled until updated.", "تبقى معطّلة حتى تُحدَّث."),
       platform=True),
    _a("conversations.messages_waiting", _W,
       B("Messages have waited too long for an answer", "رسائل طال انتظارها للرد"),
       B("Check the worker, the limits and the approval queue.", "تحقق من العامل والحدود وقائمة الاعتماد.")),
    _a("health.check_failing", _W,
       B("A health check is failing", "فحص سلامة يفشل"),
       B("See the health page for which one.", "راجع صفحة السلامة لمعرفة أي فحص.")),
    _a("network.token_failed", _C,
       B("A connected account's sign-in stopped working", "توقف تسجيل الدخول لحساب متصل"),
       B("Reconnect the account.", "أعد ربط الحساب.")),
    _a("network.quota_exhausted", _C,
       B("The network API quota is exhausted", "نفدت حصة واجهة الشبكة البرمجية"),
       B("Posting waits until the quota resets.", "ينتظر النشر حتى تتجدد الحصة.")),
    _a("model.provider_down", _W,
       B("A model provider is not answering", "مزوّد نموذج لا يستجيب"),
       B("The fallback model is used meanwhile.", "يُستخدم النموذج البديل في هذه الأثناء.")),
    _a("model.budget_exhausted", _C,
       B("The model budget is used up", "استُهلكت ميزانية النموذج"),
       B("Drafting pauses until the budget resets or rises.", "تتوقف الصياغة حتى تتجدد الميزانية أو تُرفع.")),
    _a("channel.delivery_failing", _W,
       B("Messages to a chat app are failing", "تفشل الرسائل إلى تطبيق دردشة"),
       B("Approvals may not reach reviewers.", "قد لا تصل طلبات الموافقة إلى المراجعين.")),
    _a("kill_switch.engaged", _W,
       B("The stop-all switch is on", "مفتاح الإيقاف الشامل مفعّل"),
       B("Nothing is posted until it is released.", "لن يُنشر شيء حتى يُلغى.")),
)}


@dataclass(frozen=True, slots=True)
class AlertFiring:
    """``alert_firings``: one firing of an alert, until it is resolved."""

    alert_id: str
    fingerprint: str
    fired_at: datetime
    resolved_at: datetime | None = None
    acknowledged_by: str | None = None
    details: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class HealthResult:
    """``health_checks``: the last result of one health check."""

    name: str
    state: HealthState
    latency_ms: float | None = None
    #: A safe description, never an exception's text.
    detail: str = ""


@dataclass(frozen=True, slots=True)
class SpanRef:
    """An open span, opaque to its users."""

    trace_id: str
    span_id: str


class LoggingPort(Port):
    """Where log records go, after masking."""

    @tenantless
    @abstractmethod
    async def install(self, *, level: str = "INFO", service: str = "kazsocial") -> None:
        """Configure the process's logging (handlers, format, masking filter)."""

    @abstractmethod
    async def bind(self, ctx: Context) -> dict[str, str]:
        """The fields every record in this context carries (tenant, workspace, trace)."""

    @tenantless
    @abstractmethod
    async def flush(self) -> None:
        """Write out buffered records."""


class TracingPort(Port):
    """Distributed traces (W3C trace context)."""

    @abstractmethod
    async def start_span(
        self, ctx: Context, name: str, attributes: Mapping[str, object] | None = None
    ) -> SpanRef:
        """Open a span under the context's trace."""

    @abstractmethod
    async def end_span(self, ctx: Context, span: SpanRef, *, error_code: str | None = None) -> None:
        """Close a span, marking a failure by its code."""

    @tenantless
    @abstractmethod
    async def inject(self, headers: dict[str, str]) -> None:
        """Add ``traceparent`` to outgoing headers."""

    @tenantless
    @abstractmethod
    async def extract(self, headers: Mapping[str, str]) -> str | None:
        """The trace id of an incoming request."""

    @tenantless
    @abstractmethod
    async def flush(self) -> None:
        """Export buffered spans."""


class MetricsPort(Port):
    """Counters, histograms and gauges."""

    @abstractmethod
    async def increment(
        self, ctx: Context, name: str, value: float = 1.0, labels: Mapping[str, str] | None = None
    ) -> None:
        """Add to a counter, labelled with the tenant when tenant labels are on."""

    @abstractmethod
    async def observe(
        self, ctx: Context, name: str, value: float, labels: Mapping[str, str] | None = None
    ) -> None:
        """Record one value in a histogram."""

    @abstractmethod
    async def gauge(
        self, ctx: Context, name: str, value: float, labels: Mapping[str, str] | None = None
    ) -> None:
        """Set a gauge."""

    @tenantless
    @abstractmethod
    async def record_system(
        self, name: str, value: float, kind: MetricKind, labels: Mapping[str, str] | None = None
    ) -> None:
        """An install-wide measurement (pool size, queue depth)."""

    @tenantless
    @abstractmethod
    async def exposition(self) -> bytes:
        """Every metric in Prometheus text format, for ``/metrics``."""

    @tenantless
    @abstractmethod
    async def flush(self) -> None:
        """Export buffered measurements."""


class HealthProbePort(Port):
    """Liveness, readiness and the health checks behind them."""

    @tenantless
    @abstractmethod
    async def liveness(self) -> HealthResult:
        """Whether the process should be restarted (its loop is stuck)."""

    @tenantless
    @abstractmethod
    async def readiness(self) -> list[HealthResult]:
        """Whether the process may take traffic: database, migrations, vault, cache."""

    @tenantless
    @abstractmethod
    async def run_checks(self) -> list[HealthResult]:
        """Every install-wide check, recorded in ``health_checks``."""

    @abstractmethod
    async def record(self, ctx: Context, result: HealthResult) -> None:
        """Record a check of the tenant (an X token, a chat connection)."""

    @abstractmethod
    async def tenant_checks(self, ctx: Context) -> list[HealthResult]:
        """The latest result of each of the tenant's checks."""


class AlertPort(Port):
    """Fires and resolves alerts from :data:`ALERT_CATALOGUE`, and remembers them."""

    @abstractmethod
    async def fire(
        self,
        ctx: Context,
        alert_id: str,
        *,
        fingerprint: str = "",
        details: Mapping[str, object] | None = None,
    ) -> AlertFiring:
        """Fire an alert of the tenant; the same fingerprint while firing is one alert."""

    @abstractmethod
    async def resolve(self, ctx: Context, alert_id: str, *, fingerprint: str = "") -> None:
        """Mark an alert resolved."""

    @abstractmethod
    async def acknowledge(self, ctx: Context, alert_id: str, *, fingerprint: str = "") -> None:
        """A person has seen it."""

    @abstractmethod
    async def firing(self, ctx: Context) -> list[AlertFiring]:
        """The tenant's alerts that are firing now."""

    @tenantless
    @abstractmethod
    async def fire_platform(
        self, alert_id: str, *, fingerprint: str = "", details: Mapping[str, object] | None = None
    ) -> AlertFiring:
        """Fire an install-wide alert, under the platform tenant."""

    @tenantless
    @abstractmethod
    async def resolve_platform(self, alert_id: str, *, fingerprint: str = "") -> None:
        """Resolve an install-wide alert."""


class ErrorTrackerPort(Port):
    """Unexpected errors, sent with masked context to an error tracker."""

    @abstractmethod
    async def capture(
        self, ctx: Context, error: BaseException, *, extras: Mapping[str, object] | None = None
    ) -> str | None:
        """Report an error of the tenant's work; return the tracker's event id."""

    @tenantless
    @abstractmethod
    async def capture_system(
        self, error: BaseException, *, extras: Mapping[str, object] | None = None
    ) -> str | None:
        """Report an error of install-wide work."""

    @tenantless
    @abstractmethod
    async def flush(self) -> None:
        """Send buffered reports."""
