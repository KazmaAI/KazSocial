"""Finding the organisation's words in a text, in both languages."""

from __future__ import annotations

import re

from kazsocial.kernel.text import fold

#: "And", "so", "with", "like", "for" and the article, written onto an Arabic word.
_PREFIX = "(?:[وف])?(?:[بكل])?(?:ال|لل)?"


def mentions(text: str, word: str) -> bool:
    """Whether *text* holds *word* as a word of its own, folded, with or without Arabic prefixes."""
    wanted = fold(word)
    if wanted.startswith("ال") and len(wanted) > 3:
        wanted = wanted[2:]
    return bool(wanted) and re.search(
        rf"(?<!\w){_PREFIX}{re.escape(wanted)}(?!\w)", fold(text)) is not None
