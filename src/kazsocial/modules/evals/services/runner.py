"""Running evaluation suites, comparing runs, and the release gate."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.agent.ports import AgentService
from kazsocial.modules.evals.services.judges import DualJudge
from kazsocial.modules.evals.ports import EvalCase, EvalResult, EvalRun, EvalRunId, EvalStorePort, EvalSuiteId


@dataclass(frozen=True, slots=True)
class RegressionReport:
    """How a candidate run compares with its baseline."""

    baseline: EvalRunId
    candidate: EvalRunId
    score_change: float
    newly_failed: tuple[str, ...] = ()  # case ids
    newly_passed: tuple[str, ...] = ()
    regressed: bool = False


class EvalRunner:
    """Runs suites and gates releases on them."""

    def __init__(self, store: EvalStorePort, judge: DualJudge, runtime: AgentService) -> None:
        self._store = store
        self._judge = judge
        self._runtime = runtime

    async def run_suite(self, ctx: Context, suite_id: EvalSuiteId, config: Mapping[str, str]) -> EvalRun:
        """Run every case of a suite with the given routes and prompt versions; nothing is posted."""
        not_wired("eval.runner")

    async def run_case(self, ctx: Context, case: EvalCase, run_id: EvalRunId) -> EvalResult:
        """Run one case and score it with the scorers and both judges."""
        not_wired("eval.runner.case")

    async def compare(self, ctx: Context, baseline: EvalRunId, candidate: EvalRunId) -> RegressionReport:
        """Prompt regression: what a change did to each case."""
        not_wired("eval.prompt_regression")

    async def release_gate(self, ctx: Context, run_id: EvalRunId) -> bool:
        """Whether a run is good enough to ship: every suite above its threshold, in both languages."""
        not_wired("eval.release_gate")
