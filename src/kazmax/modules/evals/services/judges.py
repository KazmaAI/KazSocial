"""Judges: an LLM judge, checked by a second judge on another model and by people."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.evals.ports import (
    EvalCase,
    EvalCaseId,
    EvalRunId,
    JudgeLabel,
    JudgePort,
    JudgeVerdict,
    Rubric,
)


class DualJudge:
    """Two judges on two different models; a disagreement goes to a person."""

    def __init__(self, first: JudgePort, second: JudgePort) -> None:
        self._first = first
        self._second = second

    async def judge(
        self, ctx: Context, case: EvalCase, output: str, rubric: Rubric
    ) -> tuple[JudgeVerdict, JudgeVerdict]:
        """Both verdicts on one output."""
        not_wired("eval.judge.second")

    async def agreement(self, ctx: Context, run_id: EvalRunId) -> float:
        """How often the two judges agreed in a run (Cohen's kappa)."""
        not_wired("eval.judge.agreement")

    async def calibrate(
        self, ctx: Context, labels: Mapping[EvalCaseId, JudgeLabel], run_id: EvalRunId
    ) -> float:
        """How well the judges agree with people's own labels on the same cases."""
        not_wired("eval.judge.calibration")
