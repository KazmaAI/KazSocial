"""The sensitive-trait guard: health, religion, politics, ethnicity, sexuality and the like.

Nothing in these categories is inferred about a person or stored: a fact
that reveals one is refused, and the span is removed from an interaction
before it is kept. The categories are :class:`~kazsocial.modules.memory.ports.SensitiveTrait`.
"""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.memory.ports import FactCandidate, SensitiveFinding, SensitiveTraitPort


class SensitiveTraitGuard:
    """Runs the tenant's sensitive-trait detectors before anything is stored."""

    def __init__(self, detectors: Sequence[SensitiveTraitPort]) -> None:
        self._detectors = detectors

    async def screen(self, ctx: Context, text: str, language: str | None) -> tuple[SensitiveFinding, ...]:
        """Every sensitive span in *text*."""
        not_wired("memory.sensitive_guard")

    async def allows_fact(self, ctx: Context, candidate: FactCandidate) -> bool:
        """Whether a fact may be stored at all."""
        not_wired("memory.sensitive_guard.facts")

    async def without_sensitive(self, ctx: Context, text: str, findings: tuple[SensitiveFinding, ...]) -> str:
        """*text* with the sensitive spans removed, before an interaction is stored."""
        not_wired("memory.sensitive_guard.redact")
