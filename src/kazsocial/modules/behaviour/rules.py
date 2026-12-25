"""How long what a member writes may be. It reaches a model as the organisation's instruction."""

from __future__ import annotations

import re
from dataclasses import fields

from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual

#: Field name to (most characters in one value, most values in a list).
_LIMITS = {
    "name": (100, 1), "description": (2000, 1), "guidelines": (2000, 1), "view": (1000, 1),
    "text": (2000, 1), "tone_note": (500, 1), "automation_disclosure": (300, 1), "subject": (200, 1),
    "signature": (100, 1), "sign_off": (100, 1), "country": (2, 1),
    "terms": (60, 50), "preferred_words": (60, 100), "avoided_words": (60, 100), "examples": (500, 10),
    "approved_hashtags": (60, 50), "link_allowlist": (253, 50), "variables": (40, 10),
    "account_ids": (36, 50),
}
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _refused(field: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(
        f"{field} is empty, too long or has too many entries. الحقل فارغ أو طويل أو كثير العناصر.",
        reason="too_long")


def check(record: object) -> None:
    """Refuse a record with a value over its limit."""
    for found in fields(record):
        limit = _LIMITS.get(found.name)
        value = getattr(record, found.name)
        if limit is None or value is None:
            continue
        longest, most = limit
        if isinstance(value, Bilingual):
            values = (value.en, value.ar)
        elif isinstance(value, (tuple, list)):
            if len(value) > most:
                raise _refused(found.name)
            values = tuple(str(item) for item in value)
        else:
            values = (str(value),)
        if any(len(item) > longest or _CONTROL.search(item) for item in values):
            raise _refused(found.name)
        if found.name in ("name", "subject") and not str(value).strip():
            raise _refused(found.name)
    chars = getattr(record, "max_chars", None)
    if chars is not None and not 1 <= chars <= 25000:
        raise _refused("max_chars")
    if getattr(record, "default_language", "ar") not in ("ar", "en"):
        raise _refused("default_language")
