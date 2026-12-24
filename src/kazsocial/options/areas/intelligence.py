"""Options of the intelligence part: the agent, behaviour, memory, knowledge, models,
tools, moderation, analytics and evaluation.

Every option names where it lives: an adapter class (``kazsocial.adapters``), a
service method (``kazsocial.services``, ``kazsocial.evals``), a value a port declares
(``kazsocial.ports``), or a table of the data model. Each area's options are
grouped in that order. Every option is a stub until it is wired.
"""

from __future__ import annotations

from pathlib import Path

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.options.model import Area, Option

_AREAS: dict[str, Area] = {
    "agent": Area.AGENT,
    "behaviour": Area.BEHAVIOUR,
    "memory": Area.MEMORY,
    "knowledge": Area.KNOWLEDGE,
    "model": Area.MODELS,
    "tool": Area.TOOLS,
    "moderation": Area.MODERATION,
    "analytics": Area.ANALYTICS,
}


#: Areas whose code moved into a module (docs/08-modules.md): area -> module. A move adds its line.
_MOVED_AREAS: dict[str, str] = {
    "models": "models",
    "knowledge": "knowledge",
    "moderation": "moderation",
    "memory": "memory",
    "behaviour": "behaviour",
    "tools": "tools",
    "agent": "agent",
    "analytics": "analytics",
}
_MODULES = Path(__file__).resolve().parents[2] / "modules"


def _moved(anchor: str) -> str:
    """*anchor*, pointing where its code lives now: a moved contract, or a moved adapter or service file."""
    for area, module in _MOVED_AREAS.items():
        if anchor.startswith(f"py:kazsocial.ports.{area}:"):
            return f"py:kazsocial.modules.{module}.ports:" + anchor.split(":", 2)[2]
        for kind in ("adapters", "services"):
            prefix = f"py:kazsocial.{kind}.{area}."
            if anchor.startswith(prefix):
                name, _, rest = anchor[len(prefix):].partition(":")
                if (_MODULES / module / kind / f"{name}.py").is_file():
                    return f"py:kazsocial.modules.{module}.{kind}.{name}:{rest}"
    return anchor


def _o(oid: str, anchor: str, en: str, ar: str, notes: str, requires: tuple[str, ...]) -> Option:
    """A stub option; its area is its id's first part."""
    area = _AREAS[oid.split(".", 1)[0]]
    return Option(oid, area, B(en, ar), _moved(anchor), requires=requires, notes=notes)


def _a(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """An adapter class under ``kazsocial.adapters``."""
    return _o(oid, f"py:kazsocial.adapters.{target}", en, ar, notes, requires)


def _s(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A service method under ``kazsocial.services``; its body raises ``NotWired(oid)``."""
    return _o(oid, f"py:kazsocial.services.{target}", en, ar, notes, requires)


def _e(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """An evaluation method under ``kazsocial.evals``; its body raises ``NotWired(oid)``."""
    return _o(oid, f"py:kazsocial.evals.{target}", en, ar, notes, requires)


def _v(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A value a port declares (an enum member or an enum) under ``kazsocial.ports``."""
    return _o(oid, f"py:kazsocial.ports.{target}", en, ar, notes, requires)


def _t(oid: str, table: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A table of the data model (docs/06-architecture.md)."""
    return _o(oid, f"table:{table}", en, ar, notes, requires)


_AGENT: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
    # -- tables
)


_MODELS: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_TOOLS: tuple[Option, ...] = (
    # -- adapters
)


_BEHAVIOUR: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
    # -- tables
)


_MEMORY: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_KNOWLEDGE: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_MODERATION: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


#: Every option of the intelligence part.
OPTIONS: tuple[Option, ...] = (
    *_AGENT, *_MODELS, *_TOOLS, *_BEHAVIOUR, *_MEMORY,
    *_KNOWLEDGE, *_MODERATION,
)
