"""The one text normaliser (docs/03-lessons.md, lesson 5).

Every comparison of text in KazSocial (search, memory, forgetting, duplicate
detection, moderation lists) folds both sides here, and nowhere else.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/documents/arabic.py`` (``fold_for_search``),
``kazma-core/kazma_core/memory/word_search.py`` (``fold``) and, for
forgetting a name in every form without the prefix trap,
``kazma-core/kazma_core/memory/mention_match.py``.
"""

from __future__ import annotations

import re
import unicodedata

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Direction

# Harakat, Quranic marks and tatweel. Letter forms are mapped after NFKC.
_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
# Invisible format characters (Unicode category Cf): zero-width space and joiner,
# ZWNJ (U+200C), bidi marks (U+200E, U+200F), BOM (U+FEFF), soft hyphen (U+00AD).
# U+200C is dropped with the rest. It is not kept as a joiner.
_LETTERS = str.maketrans({
    "\u0622": "\u0627",  # آ
    "\u0623": "\u0627",  # أ
    "\u0625": "\u0627",  # إ
    "\u0671": "\u0627",  # ٱ
    "\u0649": "\u064a",  # ى
    "\u0629": "\u0647",  # ة
})
_SPACE = re.compile(r"\s+")
# Arabic-Indic and extended Arabic-Indic digits, read as 0-9.
_DIGITS = str.maketrans("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
                        "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9",
                        "0123456789" * 2)


def fold(text: str) -> str:
    """*text* as it is compared: case, spaces, Arabic letter forms, marks and digits folded.

    Format characters are dropped, including U+200C (ZWNJ). An Arabic phone
    often puts U+200F before the first letter. That mark does not hide a word.
    """
    folded = unicodedata.normalize("NFKC", text).casefold()
    folded = "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")
    folded = _MARKS.sub("", folded).translate(_LETTERS).translate(_DIGITS)
    return _SPACE.sub(" ", folded).strip()


def same_name(name: str, text: str) -> bool:
    """Whether *text* holds *name* in one of its forms, without catching another word."""
    not_wired("core.text.same_name")


def direction_of_text(text: str) -> Direction:
    """The writing direction a text follows, from its first strong letter."""
    not_wired("core.text.direction")
