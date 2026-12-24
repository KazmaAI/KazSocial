"""Prompt-injection screening of mentions and every other piece of outside text.

The fence holds whatever the screen says; the screen adds a finding the
reviewer sees, a triage signal, and removes hidden characters.
"""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.fence import FencedText
from kazsocial.modules.moderation.ports import InjectionDetectorPort, InjectionFinding


class InjectionScreen:
    """Runs the tenant's injection detectors on outside text."""

    def __init__(self, detectors: Sequence[InjectionDetectorPort]) -> None:
        self._detectors = detectors

    async def screen(self, ctx: Context, item: FencedText) -> tuple[InjectionFinding, ...]:
        """Every injection attempt found in *item*."""
        not_wired("agent.injection_screen")

    async def strip_hidden(self, ctx: Context, text: str) -> str:
        """*text* without invisible, tag and direction-override characters."""
        not_wired("agent.injection_screen.hidden_text")
