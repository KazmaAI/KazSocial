"""The registry: every option of every area, in one tuple."""

from __future__ import annotations

import importlib
from functools import cache

from kazmax.options.model import Option

#: Every area module. A new file under ``kazmax/options/areas`` must be listed
#: here; ``tests/test_gates.py`` fails on one that is not.
AREA_MODULES: tuple[str, ...] = (
    "kazmax.options.areas.core",
    "kazmax.options.areas.x",
    "kazmax.options.areas.people",
    "kazmax.options.areas.intelligence",
    "kazmax.options.areas.platform",
)


@cache
def all_options() -> tuple[Option, ...]:
    """Every declared option, area by area."""
    out: list[Option] = []
    for name in AREA_MODULES:
        out.extend(importlib.import_module(name).OPTIONS)
    return tuple(out)


@cache
def by_id() -> dict[str, Option]:
    return {opt.id: opt for opt in all_options()}
