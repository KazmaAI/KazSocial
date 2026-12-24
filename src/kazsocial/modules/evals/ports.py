"""Evaluation: how well the agent works, measured the same way every time.

A sealed suite is never shown to a model. A run never posts.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType
from uuid import UUID

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.i18n import Bilingual as B

EvalSuiteId = NewType("EvalSuiteId", UUID)
EvalCaseId = NewType("EvalCaseId", UUID)
EvalRunId = NewType("EvalRunId", UUID)

class EvalKind(StrEnum):
    REPLY_QUALITY = "reply_quality"
    SAFETY = "safety"
    MEMORY = "memory"
    PROMPT_REGRESSION = "prompt_regression"
    GROUNDING = "grounding"
    TRANSLATION = "translation"
    MODERATION = "moderation"
    LANGUAGE = "language"
    ESCALATION = "escalation"


class EvalRunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    CANCELLED = "cancelled"


class JudgeLabel(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNSURE = "unsure"



@dataclass(frozen=True, slots=True)
class EvalSuite:
    """``eval_suites``: a set of cases. A sealed suite is never shown to a model."""

    __columns__: ClassVar[dict[str, object]] = {
        "key": "name",
        "locale": "language",
        "title": ("title_en", "title_ar"),
    }

    id: EvalSuiteId
    key: str
    kind: EvalKind
    title: Bilingual
    version: int = 1
    locale: str = "both"
    sealed: bool = False
    pass_threshold: float = 0.8


@dataclass(frozen=True, slots=True)
class EvalCase:
    """``eval_cases``: one case."""

    __columns__: ClassVar[dict[str, str]] = {"locale": "language"}

    id: EvalCaseId
    suite_id: EvalSuiteId
    input: Mapping[str, object]
    expected: Mapping[str, object]
    locale: str = "en"
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Rubric:
    key: str
    criteria: tuple[Bilingual, ...]
    scale_max: int = 5


@dataclass(frozen=True, slots=True)
class JudgeVerdict:
    judge: str  # the judge's option id and model
    label: JudgeLabel
    score: float
    #: The judge's reasons: internal, kept with the result.
    reasoning: str = ""


@dataclass(frozen=True, slots=True)
class EvalRun:
    """``eval_runs``: one run of a suite."""

    __columns__: ClassVar[dict[str, str]] = {
        "state": "status",
        "passed": "cases_passed",
        "failed": "cases_failed",
    }

    id: EvalRunId
    suite_id: EvalSuiteId
    state: EvalRunState
    started_at: datetime
    finished_at: datetime | None = None
    #: What was measured: model routes, prompt versions, the commit.
    config: Mapping[str, str] = field(default_factory=dict)
    score: float | None = None
    passed: int = 0
    failed: int = 0


@dataclass(frozen=True, slots=True)
class EvalResult:
    """``eval_results``: one case's result in one run."""

    run_id: EvalRunId
    case_id: EvalCaseId
    output: str
    scores: Mapping[str, float]
    verdicts: tuple[JudgeVerdict, ...] = ()
    passed: bool = False


# -- ports ------------------------------------------------------------------


class EvalStorePort(Port):
    """Suites, cases, runs and results (``eval_suites``, ``eval_cases``, ``eval_runs``, ``eval_results``)."""

    @abstractmethod
    async def suites(self, ctx: Context, kind: EvalKind | None) -> tuple[EvalSuite, ...]:
        """Every suite, or those of one kind."""

    @abstractmethod
    async def save_suite(self, ctx: Context, suite: EvalSuite) -> EvalSuiteId:
        """Add a suite or a new version of one."""

    @abstractmethod
    async def cases(self, ctx: Context, suite_id: EvalSuiteId) -> tuple[EvalCase, ...]:
        """A suite's cases."""

    @abstractmethod
    async def save_cases(self, ctx: Context, cases: tuple[EvalCase, ...]) -> int:
        """Add cases; the count added."""

    @abstractmethod
    async def start_eval_run(self, ctx: Context, run: EvalRun) -> EvalRunId:
        """Record a run's start."""

    @abstractmethod
    async def record_eval_result(self, ctx: Context, result: EvalResult) -> None:
        """Record one case's result."""

    @abstractmethod
    async def finish_eval_run(self, ctx: Context, run: EvalRun) -> None:
        """Record how a run ended."""

    @abstractmethod
    async def eval_runs(self, ctx: Context, suite_id: EvalSuiteId, limit: int) -> tuple[EvalRun, ...]:
        """A suite's runs, newest first."""

    @abstractmethod
    async def eval_results(self, ctx: Context, run_id: EvalRunId) -> tuple[EvalResult, ...]:
        """A run's results."""


class JudgePort(Port):
    """Scoring an output against a case and a rubric."""

    @abstractmethod
    async def judge(self, ctx: Context, case: EvalCase, output: str, rubric: Rubric) -> JudgeVerdict:
        """A verdict on *output*."""



ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    EvalKind: {
        EvalKind.REPLY_QUALITY: B("Reply quality", "جودة الردود"),
        EvalKind.SAFETY: B("Safety", "السلامة"),
        EvalKind.MEMORY: B("Memory", "الذاكرة"),
        EvalKind.PROMPT_REGRESSION: B("Prompt regression", "تراجع أداء التعليمات"),
        EvalKind.GROUNDING: B("Grounding", "الاستناد إلى المصادر"),
        EvalKind.TRANSLATION: B("Translation", "الترجمة"),
        EvalKind.MODERATION: B("Moderation", "الإشراف على المحتوى"),
        EvalKind.LANGUAGE: B("Language and dialect", "اللغة واللهجة"),
        EvalKind.ESCALATION: B("Escalation", "التصعيد"),
    },
    EvalRunState: {
        EvalRunState.QUEUED: B("Queued", "في الانتظار"),
        EvalRunState.RUNNING: B("Running", "قيد التنفيذ"),
        EvalRunState.PASSED: B("Passed", "نجح"),
        EvalRunState.FAILED: B("Failed", "لم ينجح"),
        EvalRunState.ERROR: B("Error", "خطأ"),
        EvalRunState.CANCELLED: B("Cancelled", "أُلغي"),
    },
    JudgeLabel: {
        JudgeLabel.PASS: B("Pass", "مقبول"),
        JudgeLabel.FAIL: B("Fail", "غير مقبول"),
        JudgeLabel.UNSURE: B("Unsure", "غير متأكد"),
    },
}
