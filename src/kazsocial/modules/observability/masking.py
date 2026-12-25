"""What may be written down: secrets, message words, names and handles masked.

By value: tokens, keys, addresses, handles, e-mail and phone numbers wherever they stand.
By key: whatever a field named like a secret, a text or a name holds.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

_HIDDEN = "***"
_KEY = re.compile(
    r"(?i)text|body|message|content|words|prompt|name|handle|email|phone|token|secret|passw|key|"
    r"authori[sz]ation|cookie|title|address|^user$"
)
_UUID = re.compile(r"(?i)^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_VALUES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)(?:[^/\s'\"@]*@)?([^/\s'\"?#]+)[^\s'\"]*"), r"\1\2/***"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[^\s'\",]+"), r"\1 ***"),
    (re.compile(r"(?i)\b([\w-]*(?:password|passwd|secret|token|api[_-]?key|authorization|cookie))\b"
                r"['\"]?\s*[=:]\s*(\"[^\"]*\"|'[^']*'|[^\s,;&]+)"), r"\1=***"),
    (re.compile(r"\d{6,}:[A-Za-z0-9_-]{20,}"), _HIDDEN),
    (re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"), _HIDDEN),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), _HIDDEN),
    (re.compile(r"(?<![\w@])@\w{2,}"), _HIDDEN),
    (re.compile(r"\+\d[\d ()-]{7,}\d"), _HIDDEN),
)
#: A long run of letters and digits is a key or a token, unless it is an identifier of ours.
_OPAQUE = re.compile(r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b")


def mask_text(text: str) -> str:
    """*text* on one line, with what looks like a secret, a handle or an address hidden."""
    text = " ".join(str(text).split())
    for pattern, put in _VALUES:
        text = pattern.sub(put, text)
    return _OPAQUE.sub(lambda m: m[0] if _UUID.match(m[0]) else _HIDDEN, text)


def mask_value(value: object, key: str = "", depth: int = 0) -> object:
    """*value*, safe to write: hidden whole under a telling key, else looked through."""
    if key and _KEY.search(key):
        return _HIDDEN
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return mask_text(value)[:2000]
    if isinstance(value, Mapping) and depth < 3:
        return {str(k)[:100]: mask_value(v, str(k), depth + 1) for k, v in list(value.items())[:50]}
    if isinstance(value, (list, tuple)) and depth < 3:
        return [mask_value(item, "", depth + 1) for item in value[:50]]
    return _HIDDEN
