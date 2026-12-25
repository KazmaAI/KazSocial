"""Prompt-injection screening of mentions and every other piece of outside text.

The fence holds whatever the screen says. The screen adds a finding the
reviewer sees, and removes hidden characters. A detector that is not wired
is skipped. Any other failure is a finding, and the finding carries no text.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.fence import FencedText
from kazsocial.modules.moderation.ports import InjectionDetectorPort, InjectionFinding, InjectionKind

_KEEP_CONTROLS = frozenset("\n\r\t")


class InjectionScreen:
    """Runs the tenant's injection detectors on outside text."""

    def __init__(self, detectors: Sequence[InjectionDetectorPort]) -> None:
        self._detectors = detectors

    async def screen(self, ctx: Context, item: FencedText) -> tuple[InjectionFinding, ...]:
        """Every injection attempt found in *item*."""
        text = await self.strip_hidden(ctx, item.text)
        found: list[InjectionFinding] = []
        for detector in self._detectors:
            try:
                found.extend(await detector.detect_injection(ctx, text))
            except NotWired:
                continue
            except Exception:
                found.append(InjectionFinding(InjectionKind.OVERRIDE_INSTRUCTIONS, 1.0))
        return tuple(found)

    async def strip_hidden(self, ctx: Context, text: str) -> str:
        """*text* without invisible, tag and direction-override characters."""
        del ctx
        kept: list[str] = []
        for char in text:
            code = ord(char)
            if 0xE0000 <= code <= 0xE007F:
                continue
            category = unicodedata.category(char)
            if category == "Cf":
                continue
            if category == "Cc" and char not in _KEEP_CONTROLS:
                continue
            kept.append(char)
        return "".join(kept)
