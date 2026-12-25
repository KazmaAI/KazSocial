"""Prompt-injection screening of mentions and every other piece of outside text.

The fence holds whatever the screen says. The screen adds findings the
reviewer and the person see, and removes the characters that hide or reorder
text. A detector that is not wired is skipped. A text no detector looked at,
or one a detector failed on, counts as not screened.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.fence import FencedText
from kazsocial.modules.moderation.ports import InjectionDetectorPort, InjectionFinding, InjectionKind

_log = logging.getLogger(__name__)
_KEEP_CONTROLS = frozenset("\n\r\t")
#: Characters that hide or reorder text. Joiners (U+200C, U+200D), direction marks
#: (U+200E, U+200F, U+061C) and visible format signs (U+0600..U+0605, U+06DD) stay:
#: Persian, Arabic and joined emoji are written with them.
_HIDING = frozenset(
    chr(code) for code in (
        0x00AD, 0x180E, 0x200B, *range(0x202A, 0x202F), *range(0x2060, 0x2065),
        *range(0x2066, 0x2070), 0xFEFF, *range(0xFFF9, 0xFFFC),
    )
)
#: An emoji flag of a region is a black flag and tag characters. It is kept.
_FLAG = re.compile("(\U0001F3F4[\U000E0030-\U000E007A]{1,7}\U000E007F)")


def _strip(text: str) -> str:
    kept: list[str] = []
    for char in text:
        if char in _HIDING or 0xE0000 <= ord(char) <= 0xE007F:
            continue
        if unicodedata.category(char) == "Cc" and char not in _KEEP_CONTROLS:
            continue
        kept.append(char)
    return "".join(kept)


def _clean(text: str) -> str:
    parts = _FLAG.split(text)
    return "".join(part if index % 2 else _strip(part) for index, part in enumerate(parts))


class InjectionScreen:
    """Runs the tenant's injection detectors on outside text."""

    def __init__(self, detectors: Sequence[InjectionDetectorPort]) -> None:
        self._detectors = detectors

    async def screen(self, ctx: Context, item: FencedText) -> tuple[InjectionFinding, ...]:
        """Every injection attempt found in *item*."""
        return (await self.examine(ctx, item))[0]

    async def examine(
        self, ctx: Context, item: FencedText,
    ) -> tuple[tuple[InjectionFinding, ...], bool]:
        """What was found, and whether a detector looked at *item* and none failed."""
        found: list[InjectionFinding] = []
        ran, failed = 0, False
        for detector in self._detectors:
            try:
                # The detector gets the text as it came: hidden text is one of its findings.
                found.extend(await detector.detect_injection(ctx, item.text))
                ran += 1
            except NotWired:
                continue
            except Exception as exc:  # noqa: BLE001 - counted: the draft then needs a person
                _log.warning("An injection detector gave no answer: %s", type(exc).__name__)
                failed = True
        kinds = {finding.kind for finding in found}
        if _clean(item.text) != item.text and InjectionKind.HIDDEN_TEXT not in kinds:
            found.append(InjectionFinding(InjectionKind.HIDDEN_TEXT, 0.9))
        if "<<<" in item.text:
            found.append(InjectionFinding(InjectionKind.FENCE_ESCAPE, 0.9))
        return tuple(found), bool(ran) and not failed

    async def strip_hidden(self, ctx: Context, text: str) -> str:
        """*text* without the characters that hide or reorder it."""
        del ctx
        return _clean(text)
