"""The one text normaliser (docs/03-lessons.md, lesson 5).

Every comparison of text in KazmaX (search, memory, forgetting, duplicate
detection, moderation lists) folds both sides here, and nowhere else.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/documents/arabic.py`` (``fold_for_search``),
``kazma-core/kazma_core/memory/word_search.py`` (``fold``) and, for
forgetting a name in every form without the prefix trap,
``kazma-core/kazma_core/memory/mention_match.py``.
"""

from __future__ import annotations

from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Direction


def fold(text: str) -> str:
    """*text* as it is compared: case, spaces, Arabic letter forms, marks and digits folded."""
    not_wired("core.text.fold")


def same_name(name: str, text: str) -> bool:
    """Whether *text* holds *name* in one of its forms, without catching another word."""
    not_wired("core.text.same_name")


def direction_of_text(text: str) -> Direction:
    """The writing direction a text follows, from its first strong letter."""
    not_wired("core.text.direction")
