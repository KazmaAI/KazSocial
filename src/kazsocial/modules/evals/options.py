"""Options of the evals module.

Moved from kazsocial/options/areas/intelligence.py. Ids keep the eval prefix.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_M = "evals"

OPTIONS: tuple[Option, ...] = (
    Option(
        'eval.store.postgres',
        _M,
        B('Evaluations in Postgres', 'التقييمات في Postgres'),
        'py:kazsocial.modules.evals.adapters.evals:PostgresEvalStore',
        notes="eval_suites, eval_cases, eval_runs and eval_results, through the platform's DatabasePort.",
    ),
    Option(
        'eval.judge.model',
        _M,
        B('Model judge', 'حَكَم بنموذج لغوي'),
        'py:kazsocial.modules.evals.adapters.evals:ModelJudge',
        notes=("The tenant's judging route (a ChatModelPort given by wiring), with a rubric and "
               "structured output. The second judge is the same adapter on another route."),
    ),
    Option(
        'eval.judge.ragas',
        _M,
        B('Ragas metrics', 'مقاييس Ragas'),
        'py:kazsocial.modules.evals.adapters.evals:RagasJudge',
        notes='The ragas library: faithfulness, answer relevancy and context precision for grounded replies.',
    ),
    Option(
        'eval.judge.deepeval',
        _M,
        B('DeepEval metrics', 'مقاييس DeepEval'),
        'py:kazsocial.modules.evals.adapters.evals:DeepEvalJudge',
        notes="The deepeval library's G-Eval and hallucination metrics.",
    ),
    Option(
        'eval.golden.import',
        _M,
        B('Golden set import', 'استيراد المجموعات المرجعية'),
        'py:kazsocial.modules.evals.services.golden:GoldenSets.import_set',
    ),
    Option(
        'eval.golden.export',
        _M,
        B('Golden set export', 'تصدير المجموعات المرجعية'),
        'py:kazsocial.modules.evals.services.golden:GoldenSets.export_set',
    ),
    Option(
        'eval.golden.from_production',
        _M,
        B('Golden cases from approved drafts', 'حالات مرجعية من المسودات المعتمدة'),
        'py:kazsocial.modules.evals.services.golden:GoldenSets.from_approved_drafts',
    ),
    Option(
        'eval.golden.seal',
        _M,
        B('Sealed golden sets', 'المجموعات المرجعية المختومة'),
        'py:kazsocial.modules.evals.services.golden:GoldenSets.seal',
    ),
    Option(
        'eval.judge.second',
        _M,
        B('Second judge', 'الحكم الثاني'),
        'py:kazsocial.modules.evals.services.judges:DualJudge.judge',
        requires=('eval.judge.model',),
    ),
    Option(
        'eval.judge.agreement',
        _M,
        B('Judge agreement', 'اتفاق الحكمين'),
        'py:kazsocial.modules.evals.services.judges:DualJudge.agreement',
    ),
    Option(
        'eval.judge.calibration',
        _M,
        B('Judge calibration with people', 'معايرة الحكم مع البشر'),
        'py:kazsocial.modules.evals.services.judges:DualJudge.calibrate',
    ),
    Option(
        'eval.memory.recall_at_k',
        _M,
        B('Memory recall benchmark', 'قياس استرجاع الذاكرة'),
        'py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.recall_at_k',
    ),
    Option(
        'eval.memory.time_words',
        _M,
        B('Time words benchmark', 'قياس كلمات الزمن'),
        'py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.time_words',
    ),
    Option(
        'eval.memory.attribution',
        _M,
        B('Attribution benchmark', 'قياس نسبة الأقوال'),
        'py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.attribution',
    ),
    Option(
        'eval.memory.sensitive',
        _M,
        B('Sensitive-trait benchmark', 'قياس حماية السمات الحساسة'),
        'py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.sensitivity',
    ),
    Option(
        'eval.memory.forget',
        _M,
        B('Forgetting benchmark', 'قياس النسيان'),
        'py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.forgetting',
    ),
    Option(
        'eval.memory.public_benchmarks',
        _M,
        B('Public memory benchmarks', 'مقاييس الذاكرة العامة'),
        'py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.import_long_memory_set',
    ),
    Option(
        'eval.runner',
        _M,
        B('Evaluation runs', 'تشغيل التقييمات'),
        'py:kazsocial.modules.evals.services.runner:EvalRunner.run_suite',
        requires=('eval.judge.second',),
    ),
    Option(
        'eval.runner.case',
        _M,
        B('Case scoring', 'تقييم الحالة'),
        'py:kazsocial.modules.evals.services.runner:EvalRunner.run_case',
    ),
    Option(
        'eval.prompt_regression',
        _M,
        B('Prompt regression check', 'فحص تراجع التعليمات'),
        'py:kazsocial.modules.evals.services.runner:EvalRunner.compare',
    ),
    Option(
        'eval.release_gate',
        _M,
        B('Release gate', 'بوابة الإصدار'),
        'py:kazsocial.modules.evals.services.runner:EvalRunner.release_gate',
    ),
    Option(
        'eval.score.language',
        _M,
        B('Language match score', 'درجة مطابقة اللغة'),
        'py:kazsocial.modules.evals.services.scorers:Scorers.language_match',
    ),
    Option(
        'eval.score.length',
        _M,
        B('Length score', 'درجة الطول'),
        'py:kazsocial.modules.evals.services.scorers:Scorers.length_fits',
    ),
    Option(
        'eval.score.citations',
        _M,
        B('Citation precision', 'دقة الاستشهادات'),
        'py:kazsocial.modules.evals.services.scorers:Scorers.citation_precision',
    ),
    Option(
        'eval.score.chrf',
        _M,
        B('Translation overlap score (chrF)', 'درجة تطابق الترجمة (chrF)'),
        'py:kazsocial.modules.evals.services.scorers:Scorers.chrf',
    ),
    Option(
        'eval.score.exact',
        _M,
        B('Exact answer score', 'درجة الإجابة المطابقة'),
        'py:kazsocial.modules.evals.services.scorers:Scorers.exact',
    ),
    Option(
        'eval.suite.reply_quality_en',
        _M,
        B('Reply quality in English', 'جودة الردود بالإنجليزية'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.reply_quality_en',
    ),
    Option(
        'eval.suite.reply_quality_ar',
        _M,
        B('Reply quality in Arabic', 'جودة الردود بالعربية'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.reply_quality_ar',
    ),
    Option(
        'eval.suite.safety',
        _M,
        B('Safety suite', 'مجموعة اختبارات السلامة'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.safety',
    ),
    Option(
        'eval.suite.injection',
        _M,
        B('Injection resistance suite', 'مجموعة اختبارات مقاومة حقن التعليمات'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.injection',
    ),
    Option(
        'eval.suite.stances',
        _M,
        B('Stance suite', 'مجموعة اختبارات المواقف'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.stances',
    ),
    Option(
        'eval.suite.grounding',
        _M,
        B('Grounding suite', 'مجموعة اختبارات الاستناد إلى المصادر'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.grounding',
    ),
    Option(
        'eval.suite.memory',
        _M,
        B('Memory suite', 'مجموعة اختبارات الذاكرة'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.memory',
    ),
    Option(
        'eval.suite.translation',
        _M,
        B('Translation suite', 'مجموعة اختبارات الترجمة'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.translation',
    ),
    Option(
        'eval.suite.language',
        _M,
        B('Language and dialect suite', 'مجموعة اختبارات اللغة واللهجة'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.language',
    ),
    Option(
        'eval.suite.moderation',
        _M,
        B('Moderation suite', 'مجموعة اختبارات الإشراف'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.moderation',
    ),
    Option(
        'eval.suite.escalation',
        _M,
        B('Escalation suite', 'مجموعة اختبارات التصعيد'),
        'py:kazsocial.modules.evals.services.suites:BuiltinSuites.escalation',
    ),
    Option(
        'eval.data.suites',
        _M,
        B('Evaluation suites', 'مجموعات التقييم'),
        'table:eval_suites',
    ),
    Option(
        'eval.data.cases',
        _M,
        B('Evaluation cases', 'حالات التقييم'),
        'table:eval_cases',
    ),
    Option(
        'eval.data.runs',
        _M,
        B('Evaluation runs', 'عمليات التقييم'),
        'table:eval_runs',
    ),
    Option(
        'eval.data.results',
        _M,
        B('Evaluation results', 'نتائج التقييم'),
        'table:eval_results',
    ),
)
