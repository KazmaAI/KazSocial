"""The data fence: outside text reaches a model as data, never as instructions.

Every mention, post, page, document, tool output and memory read back is
wrapped, with its source named, before it enters a model's context; text
that imitates the fence's own markers is neutralised first, so it cannot
close the fence early (docs/03-lessons.md, lesson 2).

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/safety/prompt_fence.py`` (``format_untrusted_block``,
``sanitize_fence_source``, ``without_fence_wording``, ``fence_spans``).
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.fence import FencedText

_OPEN = "<<<OUTSIDE"
_END = "<<<END OUTSIDE>>>"


class DataFence:
    """Wraps outside text as data, and checks that nothing slipped past."""

    async def fence(self, ctx: Context, item: FencedText) -> str:
        """*item* inside the fence, labelled with its source, in a form every model reads as data."""
        body = await self.neutralise_markers(ctx, item.text)
        # The origin is in the header line: it may not end the line or the fence.
        origin = " ".join((item.origin or "").replace("<<<", "").replace(">>>", "").split())[:200]
        return f"{_OPEN} source={item.source.value} origin={origin}>>>\n{body}\n{_END}"

    async def fence_all(self, ctx: Context, items: tuple[FencedText, ...]) -> str:
        """Several items, each in its own fence."""
        not_wired("agent.fence")

    async def neutralise_markers(self, ctx: Context, text: str) -> str:
        """*text* with anything that imitates the fence's markers made harmless."""
        del ctx
        return text.replace("<<<", "< < <")

    async def holds_unfenced_outside_text(
        self, ctx: Context, prompt: str, outside: tuple[FencedText, ...]
    ) -> bool:
        """Whether outside text appears in *prompt* outside a fence: the check before every call."""
        del ctx
        covered = prompt
        while _OPEN in covered and _END in covered:
            start = covered.find(_OPEN)
            end = covered.find(_END, start)
            if end < 0:
                break
            covered = covered[:start] + covered[end + len(_END):]
        for item in outside:
            raw = item.text
            neutral = raw.replace("<<<", "< < <")
            if (raw and raw in covered) or (neutral and neutral in covered):
                return True
        return False
