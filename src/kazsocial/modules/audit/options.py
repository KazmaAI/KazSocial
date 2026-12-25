"""Options of the audit module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "audit"

OPTIONS: tuple[Option, ...] = (
    # --- audit ----------------------------------------------------------------------------------------------
    Option(
        "audit.append_only", _M, B("Append-only audit log", "سجل تدقيق للإضافة فقط"),
        "table:audit_log",
        notes="A trigger refuses update, delete and truncate.",
    ),
    Option(
        "audit.export.csv", _M, B("Audit export as CSV", "تصدير سجل التدقيق بصيغة CSV"),
        "py:kazsocial.modules.audit.services.service:AuditService.export_csv",
        status=Status.WIRED,
    ),
    Option(
        "audit.export.json", _M, B("Audit export as JSON", "تصدير سجل التدقيق بصيغة JSON"),
        "py:kazsocial.modules.audit.services.service:AuditService.export_json",
        status=Status.WIRED,
    ),
    Option(
        "audit.from_events", _M,
        B("Audit entries from domain events", "قيود التدقيق من أحداث النظام"),
        "py:kazsocial.modules.audit.services.service:AuditService.record_event",
    ),
    Option(
        "audit.hash_chain", _M, B("Hash-chain verification", "التحقق من سلسلة التجزئة"),
        "py:kazsocial.modules.audit.services.service:AuditService.verify_chain",
        status=Status.WIRED,
    ),
    Option(
        "audit.log.append", _M, B("Write to the audit log", "الكتابة في سجل التدقيق"),
        "py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.append",
        status=Status.WIRED,
    ),
    Option(
        "audit.log.query", _M, B("Read the audit log", "قراءة سجل التدقيق"),
        "py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.query",
        status=Status.WIRED,
    ),
    Option(
        "audit.log.head", _M, B("The newest audit entry", "أحدث قيد تدقيق"),
        "py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.head",
        status=Status.WIRED,
    ),
    Option(
        "audit.log.verify", _M, B("Recompute the audit chain", "إعادة حساب سلسلة التدقيق"),
        "py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.verify_chain",
        status=Status.WIRED,
    ),
    Option(
        "audit.log.export", _M, B("Audit log as a file", "سجل التدقيق في ملف"),
        "py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.export",
        status=Status.WIRED,
    ),
    Option(
        "audit.log.postgres", _M,
        B("Hash-chained audit log in Postgres", "سجل تدقيق متسلسل بالتجزئة في بوستغريس"),
        "py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog",
        requires=("storage.postgres",),
    ),
    Option(
        "audit.record", _M, B("Record an audit entry", "تسجيل قيد تدقيق"),
        "py:kazsocial.modules.audit.services.service:AuditService.record",
        status=Status.WIRED,
    ),
    Option(
        "audit.seal", _M, B("Signed checkpoints of the chain", "نقاط تحقق موقّعة للسلسلة"),
        "py:kazsocial.modules.audit.services.service:AuditService.seal",
    ),
    Option(
        "audit.search", _M, B("Search the audit log", "البحث في سجل التدقيق"),
        "py:kazsocial.modules.audit.services.service:AuditService.search",
        status=Status.WIRED,
    ),
    Option(
        "audit.siem.chronicle", _M,
        B("Google Security Operations (Chronicle)", "عمليات الأمن من Google (Chronicle)"),
        "py:kazsocial.modules.observability.adapters.siem:ChronicleForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.destinations", _M, B("SIEM destinations per organisation", "وجهات SIEM لكل جهة"),
        "table:siem_destinations",
    ),
    Option(
        "audit.siem.elastic", _M, B("Elastic Security", "منصة Elastic Security"),
        "py:kazsocial.modules.observability.adapters.siem:ElasticForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.forward", _M,
        B("Forward audit records to a SIEM", "إرسال قيود التدقيق إلى نظام SIEM"),
        "py:kazsocial.modules.audit.services.service:AuditService.forward",
    ),
    Option(
        "audit.siem.qradar", _M, B("IBM QRadar", "منصة IBM QRadar"),
        "py:kazsocial.modules.observability.adapters.siem:QRadarForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.sentinel", _M, B("Microsoft Sentinel", "منصة Microsoft Sentinel"),
        "py:kazsocial.modules.observability.adapters.siem:SentinelForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.splunk", _M, B("Splunk (HTTP Event Collector)", "منصة Splunk (مجمّع أحداث HTTP)"),
        "py:kazsocial.modules.observability.adapters.siem:SplunkHecForwarder",
        requires=("audit.log.postgres",),
    ),
    Option(
        "audit.siem.syslog", _M,
        B("Syslog (RFC 5424 over TLS)", "بروتوكول Syslog (RFC 5424 عبر TLS)"),
        "py:kazsocial.modules.observability.adapters.siem:SyslogForwarder",
        requires=("audit.log.postgres",),
    ),
)
