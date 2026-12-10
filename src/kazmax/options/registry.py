"""The registry: every option, of today's areas and of the modules, in one tuple."""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from functools import cache

from kazmax.kernel.errors import ConfigError
from kazmax.kernel.loader import ModuleInfo, find_builtin
from kazmax.kernel.registry import RegistryKind, declarations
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
def area_options() -> tuple[Option, ...]:
    """The options of today's areas, area by area."""
    out: list[Option] = []
    for name in AREA_MODULES:
        out.extend(importlib.import_module(name).OPTIONS)
    return tuple(out)


def module_options(modules: Sequence[ModuleInfo]) -> tuple[Option, ...]:
    """The options *modules* declare in their ``options.py``; each names its own module as its area."""
    out: list[Option] = []
    for module in modules:
        items, problems = declarations(module)
        if problems:
            raise ConfigError("; ".join(problems))
        for kind, item in items:
            if kind is not RegistryKind.OPTIONS:
                continue
            if not isinstance(item, Option) or item.area != module.id:
                where = getattr(item, "id", repr(item))
                raise ConfigError(f"{module.id}: the option {where} must be an Option "
                                  f"whose area is '{module.id}'")
            out.append(item)
    return tuple(out)


@cache
def all_options() -> tuple[Option, ...]:
    """Every declared option: today's areas, then the built-in modules."""
    return area_options() + module_options(find_builtin())


@cache
def by_id() -> dict[str, Option]:
    return {opt.id: opt for opt in all_options()}
