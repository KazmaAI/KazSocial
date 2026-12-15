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
    "analytics": "analytics",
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
    *_KNOWLEDGE, *_MODERATION, *_TESTING,
)
