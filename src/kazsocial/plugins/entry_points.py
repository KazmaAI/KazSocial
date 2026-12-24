"""Entry points: how installed packages offer adapters (``kazsocial.adapters``) and options
(``kazsocial.options``).

:func:`discover` lists them without loading any code. Code is loaded only when an install chooses an
option, and only from a plugin that is allowed, compatible and enabled.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from importlib.metadata import EntryPoint, entry_points

from kazsocial.kernel.errors import not_wired
from kazsocial.options.model import Option
from kazsocial.modules.plugins.ports import ADAPTERS_GROUP, OPTIONS_GROUP

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EntryPointInfo:
    group: str
    name: str
    value: str
    distribution: str | None
    version: str | None


def _info(ep: EntryPoint) -> EntryPointInfo:
    dist = ep.dist
    name, version = (dist.name, dist.version) if dist else (None, None)
    return EntryPointInfo(ep.group, ep.name, ep.value, name, version)


def discover(groups: tuple[str, ...] = (ADAPTERS_GROUP, OPTIONS_GROUP)) -> list[EntryPointInfo]:
    """Every KazSocial entry point of the installed packages, without importing them."""
    out: list[EntryPointInfo] = []
    for group in groups:
        out.extend(_info(ep) for ep in entry_points(group=group))
    return sorted(out, key=lambda i: (i.group, i.name))


def load_adapter_entry_point(option_id: str) -> object | None:
    """The object a ``kazsocial.adapters`` entry point named *option_id* points to, or ``None``."""
    for ep in entry_points(group=ADAPTERS_GROUP):
        if ep.name == option_id:
            return ep.load()
    return None


def plugin_options() -> tuple[Option, ...]:
    """The options enabled plugins declare (their ``kazsocial.options`` modules' ``OPTIONS``)."""
    not_wired("plugins.options")
