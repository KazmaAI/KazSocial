"""Finding facts in an interaction, and whose statement each one is.

A deep pass (a model, with structured output) and a quick pass (no model)
find candidates. Then attribution: only the person's own words make a fact
the person's statement; quoted, forwarded or pasted text is someone else's,
and a model's reading is never anyone's own words.

Designs from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/memory/belief_extractor.py``, ``own_words.py``,
``speakers.py`` and ``outside_source.py``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.memory.ports import Episode, FactCandidate, Provenance, Speaker
from kazsocial.modules.models.ports import ChatModelPort


class FactExtractor:
    """Finds fact candidates and attributes them."""

    def __init__(self, models: ChatModelPort) -> None:
        self._models = models

    async def is_filler(self, ctx: Context, text: str) -> bool:
        """Whether an interaction holds nothing to remember ("thanks", "شكرًا"), before any model call."""
        not_wired("memory.extract.filler")

    async def deep_pass(self, ctx: Context, episode: Episode, conversation: str) -> tuple[FactCandidate, ...]:
        """Candidates from the extraction route, the interaction inside the data fence."""
        not_wired("memory.extract.deep")

    async def quick_pass(self, ctx: Context, episode: Episode) -> tuple[FactCandidate, ...]:
        """Candidates from patterns in English and Arabic, with no model."""
        not_wired("memory.extract.quick")

    async def own_words(self, ctx: Context, text: str) -> str:
        """The person's own words in *text*: without quotes, forwarded or pasted text."""
        not_wired("memory.attribution.own_words")

    async def speaker_of(self, ctx: Context, candidate: FactCandidate, episode: Episode) -> Speaker:
        """Who said it: the person only when their own words hold the value."""
        not_wired("memory.attribution.speaker")

    async def provenance_of(self, ctx: Context, episode: Episode) -> Provenance:
        """Where it came from; outside text is never the organisation's own statement."""
        not_wired("memory.attribution.provenance")
