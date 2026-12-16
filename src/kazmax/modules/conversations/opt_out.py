"""Whether a private message is an opt-out. Pure: it only folds text."""

from __future__ import annotations

from kazmax.kernel.text import fold
from kazmax.modules.conversations.ports import PRIVATE_OPT_OUT_WORDS


def is_opt_out(text: str) -> bool:
    """True when *text* is an opt-out word, or starts with one.

    Compared after :func:`kazmax.kernel.text.fold`. A sentence that only
    contains the word does not match. The next character must not be a
    letter or a digit, so ``stopwatch`` is not ``stop``.
    """
    folded = fold(text)
    if not folded:
        return False
    for word in {fold(item) for item in PRIVATE_OPT_OUT_WORDS}:
        if not word:
            continue
        if folded == word:
            return True
        if not folded.startswith(word):
            continue
        nxt = folded[len(word):len(word) + 1]
        if not nxt.isalnum():
            return True
    return False
