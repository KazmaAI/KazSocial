"""The words of a text as memory compares them, and the forms a forget by text may reach."""

from __future__ import annotations

import hashlib
import hmac
import re

from kazsocial.kernel.text import fold
from kazsocial.modules.memory.ports import MatchForm

#: The longest text a forget by text takes, in words.
MAX_PHRASE_WORDS = 8

_WORD = re.compile(r"\w+")
_PREFIXES = ("و", "ف", "ب", "ك", "ل", "وب", "ول", "وال", "بال", "فال", "كال", "لل")
_SPELLING = str.maketrans({"ؤ": "و", "ئ": "ي", "ء": "", "ی": "ي", "ک": "ك"})


def ledger_digest(tenant_id: object, kind: str, value: object) -> bytes:
    """The forget ledger's digest of an id. The database computes the same with ``sha256``."""
    return hashlib.sha256(f"{tenant_id}:{kind}:{value}".encode()).digest()


def keyed(key: bytes, value: str) -> bytes:
    """A keyed digest, for words and whatever could be guessed."""
    return hmac.new(key, value.encode(), hashlib.sha256).digest()


def words(text: str) -> list[str]:
    """The folded words of *text*."""
    return _WORD.findall(fold(text))


def phrases(text: str) -> set[str]:
    """Every run of up to ``MAX_PHRASE_WORDS`` words of *text*."""
    found = words(text)
    return {
        " ".join(found[start:start + size])
        for size in range(1, MAX_PHRASE_WORDS + 1)
        for start in range(len(found) - size + 1)
    }


def _article(word: str) -> str:
    return word[2:] if word.startswith("ال") and len(word) > 3 else "ال" + word


def variants(phrase: str, form: MatchForm) -> set[str]:
    """*phrase* in one *form*. A form that changes nothing gives an empty set."""
    parts = words(phrase)
    if not parts:
        return set()
    exact = " ".join(parts)
    arabic = "\u0600" <= parts[0][0] <= "\u06ff"
    out: set[str] = set()
    if form is MatchForm.EXACT:
        return {exact}
    if form is MatchForm.PREFIXED and arabic:
        out = {" ".join([prefix + parts[0], *parts[1:]]) for prefix in _PREFIXES}
    elif form is MatchForm.ARTICLE and arabic:
        out = {" ".join([_article(parts[0]), *parts[1:]]), " ".join(_article(part) for part in parts)}
    elif form is MatchForm.SPELLING:
        out = {exact.translate(_SPELLING)}
    elif form is MatchForm.JOINED:
        joined = "".join(parts)
        out = {joined}
        if len(parts) == 1:
            out |= {f"{joined[:at]} {joined[at:]}" for at in range(2, len(joined) - 1)}
    return out - {exact, ""}
