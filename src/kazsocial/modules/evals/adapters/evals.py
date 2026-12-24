"""Evaluation stores and judges.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.evals.ports import (
    EvalCase,
    EvalKind,
    EvalResult,
    EvalRun,
    EvalRunId,
    EvalStorePort,
    EvalSuite,
    EvalSuiteId,
    JudgePort,
    JudgeVerdict,
    Rubric,
)
from kazsocial.kernel.base import Adapter


class PostgresEvalStore(Adapter, EvalStorePort):
    """Evaluations in Postgres. Stub: every method raises NotWired.

    eval_suites, eval_cases, eval_runs and eval_results, through the platform's DatabasePort.
    """

    option_id = "eval.store.postgres"

    async def suites(self, ctx: Context, kind: EvalKind | None) -> tuple[EvalSuite, ...]:
        self._not_wired()

    async def save_suite(self, ctx: Context, suite: EvalSuite) -> EvalSuiteId:
        self._not_wired()

    async def cases(self, ctx: Context, suite_id: EvalSuiteId) -> tuple[EvalCase, ...]:
        self._not_wired()

    async def save_cases(self, ctx: Context, cases: tuple[EvalCase, ...]) -> int:
        self._not_wired()

    async def start_eval_run(self, ctx: Context, run: EvalRun) -> EvalRunId:
        self._not_wired()

    async def record_eval_result(self, ctx: Context, result: EvalResult) -> None:
        self._not_wired()

    async def finish_eval_run(self, ctx: Context, run: EvalRun) -> None:
        self._not_wired()

    async def eval_runs(self, ctx: Context, suite_id: EvalSuiteId, limit: int) -> tuple[EvalRun, ...]:
        self._not_wired()

    async def eval_results(self, ctx: Context, run_id: EvalRunId) -> tuple[EvalResult, ...]:
        self._not_wired()


class ModelJudge(Adapter, JudgePort):
    """Model judge. Stub: every method raises NotWired.

    The tenant's judging route (a ChatModelPort given by wiring), with a rubric and structured
    output; the second judge is the same adapter on another route.
    """

    option_id = "eval.judge.model"

    async def judge(self, ctx: Context, case: EvalCase, output: str, rubric: Rubric) -> JudgeVerdict:
        self._not_wired()


class RagasJudge(Adapter, JudgePort):
    """Ragas metrics. Stub: every method raises NotWired.

    The ragas library: faithfulness, answer relevancy and context precision for grounded replies.
    """

    option_id = "eval.judge.ragas"

    async def judge(self, ctx: Context, case: EvalCase, output: str, rubric: Rubric) -> JudgeVerdict:
        self._not_wired()


class DeepEvalJudge(Adapter, JudgePort):
    """DeepEval metrics. Stub: every method raises NotWired.

    The deepeval library's G-Eval and hallucination metrics.
    """

    option_id = "eval.judge.deepeval"

    async def judge(self, ctx: Context, case: EvalCase, output: str, rubric: Rubric) -> JudgeVerdict:
        self._not_wired()
