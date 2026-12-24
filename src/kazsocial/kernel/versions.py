"""The kernel's version, and whether a module's ``kernel`` spec accepts it.

A spec is a comma-separated list of clauses, each an operator (``>=``,
``<=``, ``>``, ``<``, ``==``, ``!=``) and a dotted version such as ``0.1``.
Missing parts count as zero, so ``0.1`` equals ``0.1.0``.
"""

from __future__ import annotations

import operator
import re
from collections.abc import Callable
from typing import Final

#: The kernel's own version. A module's ``kernel`` spec must accept it.
KERNEL_VERSION: Final = "0.1.0"

_VERSION = re.compile(r"\d+(\.\d+)*")
_CLAUSE = re.compile(r"(>=|<=|==|!=|>|<)\s*(\d+(?:\.\d+)*)")
_COMPARE: Final[dict[str, Callable[[object, object], bool]]] = {
    ">=": operator.ge, "<=": operator.le, ">": operator.gt,
    "<": operator.lt, "==": operator.eq, "!=": operator.ne,
}


def parse_version(text: str) -> tuple[int, ...]:
    """``"0.1.2"`` -> ``(0, 1, 2)``; ``ValueError`` for anything else."""
    if not _VERSION.fullmatch(text.strip()):
        raise ValueError(f"Not a version: {text!r}")
    return tuple(int(part) for part in text.strip().split("."))


def _padded(a: tuple[int, ...], b: tuple[int, ...]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)), b + (0,) * (width - len(b))


def satisfies(version: str, spec: str) -> bool:
    """Whether *version* meets every clause of *spec*; ``ValueError`` for a malformed spec."""
    have = parse_version(version)
    if not spec.strip():
        raise ValueError("An empty version spec.")
    ok = True
    for clause in spec.split(","):
        match = _CLAUSE.fullmatch(clause.strip())
        if match is None:
            raise ValueError(f"Not a version clause: {clause!r}")
        mine, theirs = _padded(have, parse_version(match.group(2)))
        ok = ok and _COMPARE[match.group(1)](mine, theirs)
    return ok
