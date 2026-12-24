"""Memory quality checks: duplicates, contradictions, wrong speakers, ledger breaches and more."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.memory.ports import MemoryLifecyclePort, QualityCheck, QualityFinding


class MemoryQualityService:
    """Runs the quality checks on a schedule and repairs what can be repaired."""

    def __init__(self, lifecycle: MemoryLifecyclePort) -> None:
        self._lifecycle = lifecycle

    async def run_checks(self, ctx: Context, checks: frozenset[QualityCheck]) -> tuple[QualityFinding, ...]:
        """The findings of *checks*; a ledger breach also raises an alert."""
        not_wired("memory.quality")

    async def repair(self, ctx: Context, finding: QualityFinding) -> int:
        """Repair what a finding names (re-apply the ledger, drop orphans, refresh summaries)."""
        not_wired("memory.quality.repair")
