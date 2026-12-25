"""The sensitive-trait guard: health, religion, politics, ethnicity, sexuality and the like.

Nothing in these categories is inferred about a person or stored: a fact
that reveals one is refused, and the span is removed from an interaction
before it is kept. The categories are :class:`~kazsocial.modules.memory.ports.SensitiveTrait`.
"""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.memory.ports import FactCandidate, SensitiveFinding, SensitiveTraitPort


class SensitiveTraitGuard:
    """Runs the tenant's sensitive-trait detectors before anything is stored."""

    def __init__(self, detectors: Sequence[SensitiveTraitPort]) -> None:
        self._detectors = detectors

    async def screen(self, ctx: Context, text: str, language: str | None) -> tuple[SensitiveFinding, ...]:
        """Every sensitive span in *text*."""
        if not self._detectors:
            # With nothing to check by, nothing is stored.
            raise ConfigError("No sensitive-trait guard is configured. لا يوجد حارس للسمات الحساسة.")
        found: list[SensitiveFinding] = []
        for detector in self._detectors:
            found.extend(await detector.find_sensitive(ctx, text, language))
        return tuple(found)

    async def allows_fact(self, ctx: Context, candidate: FactCandidate) -> bool:
        """Whether a fact may be stored at all."""
        text = " . ".join((
            candidate.subject, f"{candidate.predicate} {candidate.value}", candidate.quote))
        return not await self.screen(ctx, text, None)

    async def without_sensitive(self, ctx: Context, text: str, findings: tuple[SensitiveFinding, ...]) -> str:
        """*text* with the sensitive spans removed, before an interaction is stored."""
        end_of_cut = len(text)
        for start, end in sorted((finding.span for finding in findings), reverse=True):
            start, end = max(0, start), min(end, end_of_cut)
            if start < end:
                text = text[:start] + text[end:]
                end_of_cut = start
        return text.strip()
