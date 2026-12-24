"""Scorers with no model: language, length, citations, translation overlap, exact answers."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.agent.ports import DraftOutput
from kazsocial.modules.knowledge.ports import Citation


class Scorers:
    """Deterministic scores that sit beside the judges."""

    async def language_match(self, ctx: Context, output: str, expected_language: str) -> float:
        """1 when *output* is in the expected language (and Arabic register), else 0."""
        not_wired("eval.score.language")

    async def length_fits(self, ctx: Context, output: str, limit: int) -> float:
        """1 when *output* fits *limit* by X's weighted character count."""
        not_wired("eval.score.length")

    async def citation_precision(
        self, ctx: Context, draft: DraftOutput, expected: tuple[Citation, ...]
    ) -> float:
        """The share of the draft's citations that are among the expected ones."""
        not_wired("eval.score.citations")

    async def chrf(self, ctx: Context, output: str, reference: str) -> float:
        """Character n-gram F-score against a reference translation, on folded text."""
        not_wired("eval.score.chrf")

    async def exact(self, ctx: Context, output: str, expected: str) -> float:
        """1 when the folded texts are equal."""
        not_wired("eval.score.exact")
