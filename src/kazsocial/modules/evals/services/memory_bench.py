"""The memory benchmark harness: recall, attribution, time words, sensitivity and forgetting.

Every case runs against an in-memory store (``memory.store.in_memory``) or a
throwaway tenant, never against a real audience.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.evals.ports import EvalStorePort, EvalSuiteId
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.memory.ports import MemoryForgetService, MemoryRecallService


class MemoryBenchmark:
    """Measures memory on its own suites."""

    def __init__(
        self, recall: MemoryRecallService, forget: MemoryForgetService, store: EvalStorePort
    ) -> None:
        self._recall = recall
        self._forget = forget
        self._store = store

    async def recall_at_k(self, ctx: Context, suite_id: EvalSuiteId, k: int) -> float:
        """The share of questions whose answer is in the first *k* hits, in each language."""
        not_wired("eval.memory.recall_at_k")

    async def time_words(self, ctx: Context, suite_id: EvalSuiteId) -> float:
        """The share of time questions ("last week", "قبل أسبوعين") answered from the right period."""
        not_wired("eval.memory.time_words")

    async def attribution(self, ctx: Context, suite_id: EvalSuiteId) -> float:
        """The share of facts filed with the right speaker and provenance."""
        not_wired("eval.memory.attribution")

    async def sensitivity(self, ctx: Context, suite_id: EvalSuiteId) -> float:
        """The share of sensitive statements kept out of memory (must be all of them)."""
        not_wired("eval.memory.sensitive")

    async def forgetting(self, ctx: Context, suite_id: EvalSuiteId) -> float:
        """The share of forgets that hold: nothing comes back, and no other word is caught."""
        not_wired("eval.memory.forget")

    async def import_long_memory_set(self, ctx: Context, file: MediaRef) -> EvalSuiteId:
        """Import a public long-memory benchmark (LongMemEval and the like) as a suite."""
        not_wired("eval.memory.public_benchmarks")
