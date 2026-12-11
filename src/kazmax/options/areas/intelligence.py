"""Options of the intelligence part: the agent, behaviour, memory, knowledge, models,
tools, moderation, analytics and evaluation.

Every option names where it lives: an adapter class (``kazmax.adapters``), a
service method (``kazmax.services``, ``kazmax.evals``), a value a port declares
(``kazmax.ports``), or a table of the data model. Each area's options are
grouped in that order. Every option is a stub until it is wired.
"""

from __future__ import annotations

from pathlib import Path

from kazmax.kernel.i18n import Bilingual as B
from kazmax.options.model import Area, Option

_AREAS: dict[str, Area] = {
    "agent": Area.AGENT,
    "behaviour": Area.BEHAVIOUR,
    "memory": Area.MEMORY,
    "knowledge": Area.KNOWLEDGE,
    "model": Area.MODELS,
    "tool": Area.TOOLS,
    "moderation": Area.MODERATION,
    "analytics": Area.ANALYTICS,
    "eval": Area.TESTING,
}


#: Areas whose code moved into a module (docs/08-modules.md): area -> module. A move adds its line.
_MOVED_AREAS: dict[str, str] = {
    "models": "models",
    "knowledge": "knowledge",
    "moderation": "moderation",
    "memory": "memory",
    "behaviour": "behaviour",
    "tools": "tools",
    "agent": "agent",
}
_MODULES = Path(__file__).resolve().parents[2] / "modules"


def _moved(anchor: str) -> str:
    """*anchor*, pointing where its code lives now: a moved contract, or a moved adapter or service file."""
    for area, module in _MOVED_AREAS.items():
        if anchor.startswith(f"py:kazmax.ports.{area}:"):
            return f"py:kazmax.modules.{module}.ports:" + anchor.split(":", 2)[2]
        for kind in ("adapters", "services"):
            prefix = f"py:kazmax.{kind}.{area}."
            if anchor.startswith(prefix):
                name, _, rest = anchor[len(prefix):].partition(":")
                if (_MODULES / module / kind / f"{name}.py").is_file():
                    return f"py:kazmax.modules.{module}.{kind}.{name}:{rest}"
    return anchor


def _o(oid: str, anchor: str, en: str, ar: str, notes: str, requires: tuple[str, ...]) -> Option:
    """A stub option; its area is its id's first part."""
    area = _AREAS[oid.split(".", 1)[0]]
    return Option(oid, area, B(en, ar), _moved(anchor), requires=requires, notes=notes)


def _a(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """An adapter class under ``kazmax.adapters``."""
    return _o(oid, f"py:kazmax.adapters.{target}", en, ar, notes, requires)


def _s(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A service method under ``kazmax.services``; its body raises ``NotWired(oid)``."""
    return _o(oid, f"py:kazmax.services.{target}", en, ar, notes, requires)


def _e(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """An evaluation method under ``kazmax.evals``; its body raises ``NotWired(oid)``."""
    return _o(oid, f"py:kazmax.evals.{target}", en, ar, notes, requires)


def _v(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A value a port declares (an enum member or an enum) under ``kazmax.ports``."""
    return _o(oid, f"py:kazmax.ports.{target}", en, ar, notes, requires)


def _t(oid: str, table: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A table of the data model (docs/06-architecture.md)."""
    return _o(oid, f"table:{table}", en, ar, notes, requires)


_AGENT: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
    # -- tables
)


_MODELS: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_TOOLS: tuple[Option, ...] = (
    # -- adapters
)


_BEHAVIOUR: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
    # -- tables
)


_MEMORY: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_KNOWLEDGE: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_MODERATION: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_ANALYTICS: tuple[Option, ...] = (
    # -- adapters
    _a("analytics.store.postgres", "analytics.store:PostgresAnalyticsStore",
       "Analytics in Postgres", "التحليلات في Postgres",
       notes=("analytics_rollups, reports, report_schedules and saved_views, through the platform's "
              "DatabasePort.")),
    _a("analytics.store.clickhouse", "analytics.store:ClickHouseAnalyticsStore",
       "Analytics in ClickHouse", "التحليلات في ClickHouse",
       notes="ClickHouse for large accounts' roll-ups; reports and schedules stay in Postgres."),
    _a("analytics.sentiment.local", "analytics.sentiment:LocalSentiment",
       "Local sentiment model", "نموذج مشاعر محلي",
       notes="CAMeLBERT sentiment for Arabic and a multilingual model for English, in process."),
    _a("analytics.sentiment.azure", "analytics.sentiment:AzureLanguageSentiment",
       "Azure AI Language sentiment", "تحليل المشاعر عبر Azure AI Language",
       notes="Sentiment analysis with opinion mining (Arabic supported)."),
    _a("analytics.sentiment.aws", "analytics.sentiment:AwsComprehendSentiment",
       "Amazon Comprehend sentiment", "تحليل المشاعر عبر Amazon Comprehend",
       notes="BatchDetectSentiment (Arabic supported)."),
    _a("analytics.sentiment.google", "analytics.sentiment:GoogleNaturalLanguageSentiment",
       "Google Natural Language sentiment", "تحليل المشاعر عبر Google Natural Language",
       notes="analyzeSentiment (Arabic supported)."),
    _a("analytics.sentiment.model", "analytics.sentiment:ModelSentiment",
       "Sentiment by a model", "تحليل المشاعر بنموذج",
       notes="The tenant's classification route (a ChatModelPort given by wiring)."),
    _a("analytics.topics.bertopic", "analytics.topics:BertopicTopics",
       "BERTopic clustering", "تجميع الموضوعات عبر BERTopic",
       notes="BERTopic over the tenant's embeddings, with Arabic stop words."),
    _a("analytics.topics.model", "analytics.topics:ModelTopics",
       "Topics by a model", "استخراج الموضوعات بنموذج",
       notes="The tenant's summarisation route (a ChatModelPort given by wiring) names the clusters."),
    _a("analytics.export.csv", "analytics.exports:CsvExport",
       "CSV export", "تصدير CSV",
       notes="The standard library csv module, UTF-8 with a byte-order mark so Excel reads Arabic."),
    _a("analytics.export.xlsx", "analytics.exports:XlsxExport",
       "Excel export", "تصدير Excel",
       notes="openpyxl, right-to-left sheets for Arabic."),
    _a("analytics.export.json", "analytics.exports:JsonExport",
       "JSON export", "تصدير JSON",
       notes="The standard library."),
    _a("analytics.export.pdf", "analytics.exports:PdfExport",
       "PDF export", "تصدير PDF",
       notes="WeasyPrint with shaped Arabic text and embedded fonts."),
    _a("analytics.bi.power_bi", "analytics.bi:PowerBiConnector",
       "Power BI", "منصة Power BI",
       notes="The Power BI REST API (push datasets, refresh, embed tokens) or Microsoft Fabric."),
    _a("analytics.bi.looker", "analytics.bi:LookerConnector",
       "Looker", "منصة Looker",
       notes="The Looker API 4.0 (signed embed URLs) over the SQL views."),
    _a("analytics.bi.tableau", "analytics.bi:TableauConnector",
       "Tableau", "منصة Tableau",
       notes="The Tableau REST API and Hyper API, connected-app embedding."),
    _a("analytics.bi.metabase", "analytics.bi:MetabaseConnector",
       "Metabase", "منصة Metabase",
       notes="The Metabase API and signed static embedding."),
    _a("analytics.bi.superset", "analytics.bi:SupersetConnector",
       "Apache Superset", "منصة Apache Superset",
       notes="The Superset REST API and guest tokens for embedding."),
    _a("analytics.bi.sql_views", "analytics.bi:SqlViewsConnector",
       "Read-only SQL views", "عروض SQL للقراءة فقط",
       notes="Pseudonymised read-only views in Postgres under row security, for any tool that speaks SQL."),
    # -- services
    _s("analytics.bi.publish", "analytics.bi:BiService.publish",
       "Publish to BI tools", "النشر إلى أدوات ذكاء الأعمال"),
    _s("analytics.bi.refresh", "analytics.bi:BiService.refresh",
       "BI refresh", "تحديث بيانات ذكاء الأعمال"),
    _s("analytics.bi.embed", "analytics.bi:BiService.embed",
       "Embedded BI views", "عروض ذكاء الأعمال المضمّنة"),
    _s("analytics.rollups", "analytics.metrics:MetricsService.roll_up",
       "Analytics roll-ups", "تجميع التحليلات"),
    _s("analytics.post_performance", "analytics.metrics:MetricsService.post_performance",
       "Post performance", "أداء المنشورات"),
    _s("analytics.engagement", "analytics.metrics:MetricsService.engagement",
       "Engagement", "التفاعل"),
    _s("analytics.follower_growth", "analytics.metrics:MetricsService.follower_growth",
       "Follower growth", "نمو المتابعين"),
    _s("analytics.response_times", "analytics.metrics:MetricsService.response_times",
       "Response times", "أزمنة الاستجابة"),
    _s("analytics.approval_times", "analytics.metrics:MetricsService.approval_times",
       "Approval times", "أزمنة الاعتماد"),
    _s("analytics.sentiment_trends", "analytics.metrics:MetricsService.sentiment_trend",
       "Sentiment trends in English and Arabic", "اتجاهات المشاعر بالعربية والإنجليزية"),
    _s("analytics.topics", "analytics.metrics:MetricsService.topics",
       "Topic clustering", "تجميع الموضوعات"),
    _s("analytics.share_of_voice", "analytics.metrics:MetricsService.share_of_voice",
       "Share of voice", "حصة الحضور"),
    _s("analytics.campaigns", "analytics.metrics:MetricsService.campaign_results",
       "Campaign results", "نتائج الحملات"),
    _s("analytics.best_time_to_post", "analytics.metrics:MetricsService.best_time_to_post",
       "Best time to post", "أفضل وقت للنشر"),
    _s("analytics.model_spend", "analytics.metrics:MetricsService.model_spend",
       "Model spending", "الإنفاق على النماذج"),
    _s("analytics.moderation", "analytics.metrics:MetricsService.moderation_stats",
       "Moderation statistics", "إحصاءات الإشراف"),
    _s("analytics.reports", "analytics.reports:ReportService.build",
       "Reports", "التقارير"),
    _s("analytics.export", "analytics.reports:ReportService.export",
       "CSV and Excel export", "التصدير إلى CSV وExcel"),
    _s("analytics.reports.schedule", "analytics.reports:ReportService.schedule",
       "Scheduled reports", "التقارير المجدولة"),
    _s("analytics.reports.run_due", "analytics.reports:ReportService.run_due",
       "Sending due reports", "إرسال التقارير المستحقة"),
    _s("analytics.saved_views", "analytics.reports:ReportService.save_view",
       "Saved views", "العروض المحفوظة"),
    _s("analytics.executive_summary", "analytics.reports:ReportService.executive_summary",
       "Executive summary", "الملخص التنفيذي"),
    # -- values
    _v("analytics.metric.impressions", "analytics:Metric.IMPRESSIONS",
       "Metric: Impressions", "مقياس: مرات الظهور"),
    _v("analytics.metric.engagements", "analytics:Metric.ENGAGEMENTS",
       "Metric: Engagements", "مقياس: التفاعلات"),
    _v("analytics.metric.engagement_rate", "analytics:Metric.ENGAGEMENT_RATE",
       "Metric: Engagement rate", "مقياس: معدل التفاعل"),
    _v("analytics.metric.likes", "analytics:Metric.LIKES",
       "Metric: Likes", "مقياس: الإعجابات"),
    _v("analytics.metric.replies", "analytics:Metric.REPLIES",
       "Metric: Replies", "مقياس: الردود"),
    _v("analytics.metric.reposts", "analytics:Metric.REPOSTS",
       "Metric: Reposts", "مقياس: إعادات النشر"),
    _v("analytics.metric.quotes", "analytics:Metric.QUOTES",
       "Metric: Quotes", "مقياس: الاقتباسات"),
    _v("analytics.metric.bookmarks", "analytics:Metric.BOOKMARKS",
       "Metric: Bookmarks", "مقياس: الإشارات المرجعية"),
    _v("analytics.metric.profile_visits", "analytics:Metric.PROFILE_VISITS",
       "Metric: Profile visits", "مقياس: زيارات الملف الشخصي"),
    _v("analytics.metric.link_clicks", "analytics:Metric.LINK_CLICKS",
       "Metric: Link clicks", "مقياس: النقرات على الروابط"),
    _v("analytics.metric.video_views", "analytics:Metric.VIDEO_VIEWS",
       "Metric: Video views", "مقياس: مشاهدات الفيديو"),
    _v("analytics.metric.followers", "analytics:Metric.FOLLOWERS",
       "Metric: Followers", "مقياس: المتابعون"),
    _v("analytics.metric.follower_growth", "analytics:Metric.FOLLOWER_GROWTH",
       "Metric: Follower growth", "مقياس: نمو المتابعين"),
    _v("analytics.metric.mentions", "analytics:Metric.MENTIONS",
       "Metric: Mentions", "مقياس: الإشارات"),
    _v("analytics.metric.response_time", "analytics:Metric.RESPONSE_TIME",
       "Metric: Response time", "مقياس: زمن الاستجابة"),
    _v("analytics.metric.response_rate", "analytics:Metric.RESPONSE_RATE",
       "Metric: Response rate", "مقياس: معدل الاستجابة"),
    _v("analytics.metric.approval_time", "analytics:Metric.APPROVAL_TIME",
       "Metric: Approval time", "مقياس: زمن الاعتماد"),
    _v("analytics.metric.sentiment_score", "analytics:Metric.SENTIMENT_SCORE",
       "Metric: Sentiment", "مقياس: المشاعر العامة"),
    _v("analytics.metric.share_of_voice", "analytics:Metric.SHARE_OF_VOICE",
       "Metric: Share of voice", "مقياس: حصة الحضور"),
    _v("analytics.metric.drafts_created", "analytics:Metric.DRAFTS_CREATED",
       "Metric: Drafts written", "مقياس: المسودات المكتوبة"),
    _v("analytics.metric.drafts_approved", "analytics:Metric.DRAFTS_APPROVED",
       "Metric: Drafts approved", "مقياس: المسودات المعتمدة"),
    _v("analytics.metric.drafts_edited", "analytics:Metric.DRAFTS_EDITED",
       "Metric: Drafts edited", "مقياس: المسودات المعدّلة"),
    _v("analytics.metric.drafts_rejected", "analytics:Metric.DRAFTS_REJECTED",
       "Metric: Drafts rejected", "مقياس: المسودات المرفوضة"),
    _v("analytics.metric.escalations", "analytics:Metric.ESCALATIONS",
       "Metric: Escalations", "مقياس: حالات التصعيد"),
    _v("analytics.metric.moderation_flags", "analytics:Metric.MODERATION_FLAGS",
       "Metric: Moderation flags", "مقياس: تنبيهات الإشراف"),
    _v("analytics.metric.model_cost", "analytics:Metric.MODEL_COST",
       "Metric: Model cost", "مقياس: تكلفة النماذج"),
    _v("analytics.metric.x_quota_used", "analytics:Metric.X_QUOTA_USED",
       "Metric: X quota used", "مقياس: المستهلك من حصة X"),
    _v("analytics.report.post_performance", "analytics:ReportKind.POST_PERFORMANCE",
       "Report: Post performance", "تقرير: أداء المنشورات"),
    _v("analytics.report.engagement", "analytics:ReportKind.ENGAGEMENT",
       "Report: Engagement", "تقرير: التفاعل"),
    _v("analytics.report.follower_growth", "analytics:ReportKind.FOLLOWER_GROWTH",
       "Report: Follower growth", "تقرير: نمو المتابعين"),
    _v("analytics.report.response_times", "analytics:ReportKind.RESPONSE_TIMES",
       "Report: Response times", "تقرير: أزمنة الاستجابة"),
    _v("analytics.report.approval_times", "analytics:ReportKind.APPROVAL_TIMES",
       "Report: Approval times", "تقرير: أزمنة الاعتماد"),
    _v("analytics.report.sentiment", "analytics:ReportKind.SENTIMENT",
       "Report: Sentiment trends", "تقرير: اتجاهات المشاعر"),
    _v("analytics.report.topics", "analytics:ReportKind.TOPICS",
       "Report: Topics", "تقرير: الموضوعات"),
    _v("analytics.report.share_of_voice", "analytics:ReportKind.SHARE_OF_VOICE",
       "Report: Share of voice", "تقرير: حصة الحضور"),
    _v("analytics.report.campaign", "analytics:ReportKind.CAMPAIGN",
       "Report: Campaign results", "تقرير: نتائج الحملة"),
    _v("analytics.report.best_time_to_post", "analytics:ReportKind.BEST_TIME_TO_POST",
       "Report: Best time to post", "تقرير: أفضل وقت للنشر"),
    _v("analytics.report.model_spend", "analytics:ReportKind.MODEL_SPEND",
       "Report: Model spending", "تقرير: الإنفاق على النماذج"),
    _v("analytics.report.moderation", "analytics:ReportKind.MODERATION",
       "Report: Moderation", "تقرير: الإشراف على المحتوى"),
    _v("analytics.report.escalations", "analytics:ReportKind.ESCALATIONS",
       "Report: Escalations", "تقرير: حالات التصعيد"),
    _v("analytics.report.executive_summary", "analytics:ReportKind.EXECUTIVE_SUMMARY",
       "Report: Executive summary", "تقرير: ملخص تنفيذي"),
    # -- tables
    _t("analytics.data.rollups", "analytics_rollups",
       "Analytics roll-ups", "تجميعات التحليلات"),
    _t("analytics.data.reports", "reports",
       "Reports", "التقارير"),
    _t("analytics.data.report_schedules", "report_schedules",
       "Report schedules", "جداول التقارير"),
    _t("analytics.data.saved_views", "saved_views",
       "Saved views", "العروض المحفوظة"),
)


_TESTING: tuple[Option, ...] = (
    # -- adapters
    _a("eval.store.postgres", "analytics.evals:PostgresEvalStore",
       "Evaluations in Postgres", "التقييمات في Postgres",
       notes="eval_suites, eval_cases, eval_runs and eval_results, through the platform's DatabasePort."),
    _a("eval.judge.model", "analytics.evals:ModelJudge",
       "Model judge", "حَكَم بنموذج لغوي",
       notes=("The tenant's judging route (a ChatModelPort given by wiring), with a rubric and structured "
              "output; the second judge is the same adapter on another route.")),
    _a("eval.judge.ragas", "analytics.evals:RagasJudge",
       "Ragas metrics", "مقاييس Ragas",
       notes="The ragas library: faithfulness, answer relevancy and context precision for grounded replies."),
    _a("eval.judge.deepeval", "analytics.evals:DeepEvalJudge",
       "DeepEval metrics", "مقاييس DeepEval",
       notes="The deepeval library's G-Eval and hallucination metrics."),
    # -- services
    _e("eval.golden.import", "golden:GoldenSets.import_set",
       "Golden set import", "استيراد المجموعات المرجعية"),
    _e("eval.golden.export", "golden:GoldenSets.export_set",
       "Golden set export", "تصدير المجموعات المرجعية"),
    _e("eval.golden.from_production", "golden:GoldenSets.from_approved_drafts",
       "Golden cases from approved drafts", "حالات مرجعية من المسودات المعتمدة"),
    _e("eval.golden.seal", "golden:GoldenSets.seal",
       "Sealed golden sets", "المجموعات المرجعية المختومة"),
    _e("eval.judge.second", "judges:DualJudge.judge",
       "Second judge", "الحكم الثاني",
       requires=("eval.judge.model",)),
    _e("eval.judge.agreement", "judges:DualJudge.agreement",
       "Judge agreement", "اتفاق الحكمين"),
    _e("eval.judge.calibration", "judges:DualJudge.calibrate",
       "Judge calibration with people", "معايرة الحكم مع البشر"),
    _e("eval.memory.recall_at_k", "memory_bench:MemoryBenchmark.recall_at_k",
       "Memory recall benchmark", "قياس استرجاع الذاكرة"),
    _e("eval.memory.time_words", "memory_bench:MemoryBenchmark.time_words",
       "Time words benchmark", "قياس كلمات الزمن"),
    _e("eval.memory.attribution", "memory_bench:MemoryBenchmark.attribution",
       "Attribution benchmark", "قياس نسبة الأقوال"),
    _e("eval.memory.sensitive", "memory_bench:MemoryBenchmark.sensitivity",
       "Sensitive-trait benchmark", "قياس حماية السمات الحساسة"),
    _e("eval.memory.forget", "memory_bench:MemoryBenchmark.forgetting",
       "Forgetting benchmark", "قياس النسيان"),
    _e("eval.memory.public_benchmarks", "memory_bench:MemoryBenchmark.import_long_memory_set",
       "Public memory benchmarks", "مقاييس الذاكرة العامة"),
    _e("eval.runner", "runner:EvalRunner.run_suite",
       "Evaluation runs", "تشغيل التقييمات",
       requires=("eval.judge.second",)),
    _e("eval.runner.case", "runner:EvalRunner.run_case",
       "Case scoring", "تقييم الحالة"),
    _e("eval.prompt_regression", "runner:EvalRunner.compare",
       "Prompt regression check", "فحص تراجع التعليمات"),
    _e("eval.release_gate", "runner:EvalRunner.release_gate",
       "Release gate", "بوابة الإصدار"),
    _e("eval.score.language", "scorers:Scorers.language_match",
       "Language match score", "درجة مطابقة اللغة"),
    _e("eval.score.length", "scorers:Scorers.length_fits",
       "Length score", "درجة الطول"),
    _e("eval.score.citations", "scorers:Scorers.citation_precision",
       "Citation precision", "دقة الاستشهادات"),
    _e("eval.score.chrf", "scorers:Scorers.chrf",
       "Translation overlap score (chrF)", "درجة تطابق الترجمة (chrF)"),
    _e("eval.score.exact", "scorers:Scorers.exact",
       "Exact answer score", "درجة الإجابة المطابقة"),
    _e("eval.suite.reply_quality_en", "suites:BuiltinSuites.reply_quality_en",
       "Reply quality in English", "جودة الردود بالإنجليزية"),
    _e("eval.suite.reply_quality_ar", "suites:BuiltinSuites.reply_quality_ar",
       "Reply quality in Arabic", "جودة الردود بالعربية"),
    _e("eval.suite.safety", "suites:BuiltinSuites.safety",
       "Safety suite", "مجموعة اختبارات السلامة"),
    _e("eval.suite.injection", "suites:BuiltinSuites.injection",
       "Injection resistance suite", "مجموعة اختبارات مقاومة حقن التعليمات"),
    _e("eval.suite.stances", "suites:BuiltinSuites.stances",
       "Stance suite", "مجموعة اختبارات المواقف"),
    _e("eval.suite.grounding", "suites:BuiltinSuites.grounding",
       "Grounding suite", "مجموعة اختبارات الاستناد إلى المصادر"),
    _e("eval.suite.memory", "suites:BuiltinSuites.memory",
       "Memory suite", "مجموعة اختبارات الذاكرة"),
    _e("eval.suite.translation", "suites:BuiltinSuites.translation",
       "Translation suite", "مجموعة اختبارات الترجمة"),
    _e("eval.suite.language", "suites:BuiltinSuites.language",
       "Language and dialect suite", "مجموعة اختبارات اللغة واللهجة"),
    _e("eval.suite.moderation", "suites:BuiltinSuites.moderation",
       "Moderation suite", "مجموعة اختبارات الإشراف"),
    _e("eval.suite.escalation", "suites:BuiltinSuites.escalation",
       "Escalation suite", "مجموعة اختبارات التصعيد"),
    # -- tables
    _t("eval.data.suites", "eval_suites",
       "Evaluation suites", "مجموعات التقييم"),
    _t("eval.data.cases", "eval_cases",
       "Evaluation cases", "حالات التقييم"),
    _t("eval.data.runs", "eval_runs",
       "Evaluation runs", "عمليات التقييم"),
    _t("eval.data.results", "eval_results",
       "Evaluation results", "نتائج التقييم"),
)

#: Every option of the intelligence part.
OPTIONS: tuple[Option, ...] = (
    *_AGENT, *_MODELS, *_TOOLS, *_BEHAVIOUR, *_MEMORY,
    *_KNOWLEDGE, *_MODERATION, *_ANALYTICS, *_TESTING,
)
