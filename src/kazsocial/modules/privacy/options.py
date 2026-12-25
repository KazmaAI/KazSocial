"""Options of the privacy module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "privacy"

OPTIONS: tuple[Option, ...] = (
    # --- privacy --------------------------------------------------------------------------------------------
    Option(
        "privacy.breach.notify", _M,
        B("Breach notification within the legal deadline", "الإبلاغ عن الخرق ضمن المهلة القانونية"),
        "py:kazsocial.modules.privacy.services.breaches:BreachService.notify_authority",
    ),
    Option(
        "privacy.breach.record", _M, B("Record a breach", "تسجيل خرق للبيانات"),
        "py:kazsocial.modules.privacy.services.breaches:BreachService.record",
    ),
    Option(
        "privacy.breach.register", _M, B("Breach register", "سجل خروقات البيانات"),
        "table:breach_records",
    ),
    Option(
        "privacy.consent.check", _M,
        B("Check consent before use", "التحقق من الموافقة قبل الاستخدام"),
        "py:kazsocial.modules.privacy.services.consent:ConsentService.has_consent",
        status=Status.WIRED,
    ),
    Option(
        "privacy.consent.grant", _M, B("Record consent", "تسجيل الموافقة"),
        "py:kazsocial.modules.privacy.services.consent:ConsentService.grant",
        status=Status.WIRED,
    ),
    Option(
        "privacy.consent.records", _M, B("Consent records", "سجلات الموافقات"),
        "table:consent_records",
    ),
    Option(
        "privacy.consent.withdraw", _M, B("Withdraw consent", "سحب الموافقة"),
        "py:kazsocial.modules.privacy.services.consent:ConsentService.withdraw",
        status=Status.WIRED,
    ),
    Option(
        "privacy.deletion_receipts", _M, B("Deletion receipts", "إيصالات الحذف"),
        "table:deletion_receipts",
    ),
    Option(
        "privacy.dsr.access", _M, B("Right of access", "حق الاطلاع"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.access",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.deadlines", _M, B("Request deadlines per law", "مهل الطلبات حسب القانون"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.due_date",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.delete", _M, B("Right to erasure", "حق المحو"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.erase",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.export", _M, B("Data portability export", "تصدير البيانات لنقلها"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.export",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.object", _M, B("Right to object", "حق الاعتراض"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.object_to_processing",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.receive", _M, B("Receive a data subject request", "استلام طلب صاحب البيانات"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.receive",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.records", _M, B("Data subject request records", "سجلات طلبات أصحاب البيانات"),
        "table:data_subject_requests",
    ),
    Option(
        "privacy.dsr.rectify", _M, B("Right to rectification", "حق التصحيح"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.rectify",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.restrict", _M, B("Right to restrict processing", "حق تقييد المعالجة"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.restrict",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.refuse", _M, B("Refuse a data subject request", "رفض طلب صاحب البيانات"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.refuse",
        status=Status.WIRED,
    ),
    Option(
        "privacy.dsr.verify_identity", _M, B("Verify the requester", "التحقق من هوية مقدّم الطلب"),
        "py:kazsocial.modules.privacy.services.subjects:DataSubjectService.verify_identity",
        status=Status.WIRED,
    ),
    Option(
        "privacy.erasure.tables", _M,
        B("Register-driven erasure of Postgres tables", "محو بيانات جداول بوستغريس وفق سجل الجداول"),
        "py:kazsocial.modules.privacy.adapters.privacy:PostgresTableEraser",
        requires=("storage.postgres", "privacy.store.postgres"),
    ),
    Option(
        "privacy.law.ae_pdpl", _M,
        B("UAE Personal Data Protection Law", "قانون حماية البيانات الشخصية في الإمارات"),
        "py:kazsocial.modules.privacy.services.law_profiles:UAE_PDPL",
        notes="Federal Decree-Law No. 45 of 2021. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.bh_pdpl", _M,
        B("Bahrain Personal Data Protection Law", "قانون حماية البيانات الشخصية في البحرين"),
        "py:kazsocial.modules.privacy.services.law_profiles:BAHRAIN_PDPL",
        notes="Law No. 30 of 2018. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.custom", _M, B("A custom law profile", "ملف قانوني مخصّص"),
        "py:kazsocial.modules.privacy.services.law_profiles:LawProfile",
    ),
    Option(
        "privacy.law.eg_pdpl", _M,
        B("Egypt Personal Data Protection Law", "قانون حماية البيانات الشخصية في مصر"),
        "py:kazsocial.modules.privacy.services.law_profiles:EGYPT_PDPL",
        notes="Law No. 151 of 2020. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.gdpr", _M,
        B("EU General Data Protection Regulation", "اللائحة العامة لحماية البيانات في الاتحاد الأوروبي"),
        "py:kazsocial.modules.privacy.services.law_profiles:GDPR",
        notes="Regulation (EU) 2016/679. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.jo_pdpl", _M,
        B("Jordan Personal Data Protection Law", "قانون حماية البيانات الشخصية في الأردن"),
        "py:kazsocial.modules.privacy.services.law_profiles:JORDAN_PDPL",
        notes="Law No. 24 of 2023. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.kw_dppr", _M,
        B("Kuwait Data Privacy Protection Regulation", "لائحة حماية خصوصية البيانات في الكويت"),
        "py:kazsocial.modules.privacy.services.law_profiles:KUWAIT_DPPR",
        notes="Issued by CITRA. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.om_pdpl", _M,
        B("Oman Personal Data Protection Law", "قانون حماية البيانات الشخصية في سلطنة عُمان"),
        "py:kazsocial.modules.privacy.services.law_profiles:OMAN_PDPL",
        notes="Royal Decree No. 6/2022. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.qa_pdppl", _M,
        B("Qatar Personal Data Privacy Protection Law", "قانون حماية خصوصية البيانات الشخصية في قطر"),
        "py:kazsocial.modules.privacy.services.law_profiles:QATAR_PDPPL",
        notes="Law No. 13 of 2016. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.law.sa_pdpl", _M,
        B("Saudi Personal Data Protection Law", "نظام حماية البيانات الشخصية في السعودية"),
        "py:kazsocial.modules.privacy.services.law_profiles:SAUDI_PDPL",
        notes="Overseen by SDAIA. Verify against the current text before wiring.",
    ),
    Option(
        "privacy.legal_holds", _M, B("Legal hold records", "سجلات الحفظ القانوني"),
        "table:legal_holds",
    ),
    Option(
        "privacy.legal_holds.place", _M, B("Place a legal hold", "فرض حفظ قانوني"),
        "py:kazsocial.modules.privacy.services.holds:LegalHoldService.place",
        status=Status.WIRED,
    ),
    Option(
        "privacy.legal_holds.precedence", _M,
        B("Hold or deletion: which wins", "الحفظ أم الحذف: أيهما يغلب"),
        "py:kazsocial.modules.privacy.services.holds:LegalHoldService.decide",
        status=Status.WIRED,
        notes="Set per data class; every decision is written to the audit log.",
    ),
    Option(
        "privacy.legal_holds.release", _M, B("Release a legal hold", "رفع الحفظ القانوني"),
        "py:kazsocial.modules.privacy.services.holds:LegalHoldService.release",
        status=Status.WIRED,
    ),
    Option(
        "privacy.no_sensitive_inference", _M,
        B("No inference of sensitive traits", "منع استنتاج السمات الحساسة"),
        "py:kazsocial.modules.privacy.services.sensitive:SensitiveInferenceGuard.check",
        notes=(
            "Health, religion, politics and the other categories in SENSITIVE_CATEGORIES are never inferred."
        ),
    ),
    Option(
        "privacy.offboarding.erase", _M, B("Erase an organisation's data", "محو بيانات جهة"),
        "py:kazsocial.modules.privacy.services.offboarding:OffboardingService.erase_tenant",
        notes="Legal holds still apply; a receipt is written.",
    ),
    Option(
        "privacy.offboarding.export", _M,
        B("Export everything when an organisation leaves", "تصدير كل البيانات عند مغادرة الجهة"),
        "py:kazsocial.modules.privacy.services.offboarding:OffboardingService.export_all",
    ),
    Option(
        "privacy.pseudonymise.hmac", _M,
        B("Keyed pseudonyms (HMAC-SHA256)", "أسماء مستعارة بمفتاح (HMAC-SHA256)"),
        "py:kazsocial.modules.privacy.adapters.pseudonym:HmacPseudonymiser",
    ),
    Option(
        "privacy.residency.enforce", _M,
        B("Refuse transfers outside the region", "رفض نقل البيانات خارج المنطقة"),
        "py:kazsocial.modules.privacy.services.residency:ResidencyService.check_destination",
    ),
    Option(
        "privacy.residency.region", _M,
        B("Data residency per organisation", "إقامة البيانات لكل جهة"),
        "py:kazsocial.modules.privacy.services.residency:ResidencyService.region_of",
    ),
    Option(
        "privacy.retention.rules", _M,
        B("Retention rules per data class", "قواعد الاحتفاظ لكل فئة بيانات"),
        "table:retention_policies",
    ),
    Option(
        "privacy.retention.set", _M, B("Set a retention rule", "ضبط قاعدة احتفاظ"),
        "py:kazsocial.modules.privacy.services.retention:RetentionService.set_rule",
        status=Status.WIRED,
    ),
    Option(
        "privacy.retention.sweep", _M, B("Apply retention", "تطبيق قواعد الاحتفاظ"),
        "py:kazsocial.modules.privacy.services.retention:RetentionService.sweep",
        status=Status.WIRED,
    ),
    Option(
        "privacy.ropa", _M, B("Record of processing activities", "سجل أنشطة المعالجة"),
        "table:processing_records",
    ),
    Option(
        "privacy.ropa.export", _M, B("Export the record of processing", "تصدير سجل أنشطة المعالجة"),
        "py:kazsocial.modules.privacy.services.ropa:ProcessingRecordService.export",
    ),
    Option(
        "privacy.store.postgres", _M,
        B("Privacy records in Postgres", "سجلات الخصوصية في بوستغريس"),
        "py:kazsocial.modules.privacy.adapters.privacy:PostgresPrivacyStore",
        status=Status.WIRED,
        requires=("storage.postgres",),
    ),
)
