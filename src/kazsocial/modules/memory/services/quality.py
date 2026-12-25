"""Memory quality checks: duplicates, contradictions, wrong speakers, ledger breaches and more."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.modules.memory.ports import (
    MAX_LIMIT,
    ForgetEntry,
    ForgetKey,
    ForgetReason,
    ForgetScope,
    MemoryLifecyclePort,
    QualityCheck,
    QualityFinding,
)
from kazsocial.modules.memory.words import ledger_digest

#: How each repairable finding is removed: the scope, the ledger's name for its ids, and why.
_REPAIRS = {
    QualityCheck.DUPLICATE_FACTS: (ForgetScope.FACT, "fact", ForgetReason.QUALITY),
    QualityCheck.SENSITIVE_LEAK: (ForgetScope.FACT, "fact", ForgetReason.SENSITIVE_DATA),
    QualityCheck.UNSYNCED_NETWORK_DELETIONS:
        (ForgetScope.EPISODE, "episode", ForgetReason.NETWORK_DELETION),
    QualityCheck.ORPHAN_VECTORS: (ForgetScope.PERSON, "", ForgetReason.QUALITY),
}


class MemoryQualityService:
    """Runs the quality checks on a schedule and repairs what can be repaired."""

    def __init__(self, lifecycle: MemoryLifecyclePort) -> None:
        self._lifecycle = lifecycle

    async def run_checks(self, ctx: Context, checks: frozenset[QualityCheck]) -> tuple[QualityFinding, ...]:
        """The findings of *checks*; a ledger breach also raises an alert."""
        return tuple([
            await self._lifecycle.quality_findings(ctx, check, MAX_LIMIT)
            for check in sorted(checks)
        ])

    async def repair(self, ctx: Context, finding: QualityFinding) -> int:
        """Repair what a finding names (re-apply the ledger, drop orphans, refresh summaries)."""
        how = _REPAIRS.get(finding.check)
        if how is None:
            return 0  # needs a person, or the forget service
        scope, kind, reason = how
        if kind and not finding.examples:
            return 0
        keys = tuple(
            ForgetKey(scope, ledger_digest(ctx.tenant_id, kind, item).hex())
            for item in finding.examples
        ) if kind else ()
        counts = await self._lifecycle.apply_forget(ctx, ForgetEntry(
            seq=0, scope=scope, reason=reason, keys=keys, forms=frozenset(),
            requested_at=datetime.now(timezone.utc)))
        return counts.facts + counts.episodes + counts.vectors
