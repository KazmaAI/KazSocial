"""Paths and module paths named in the agent docs exist.

The architecture, the conventions and AGENTS.md are checked. A backtick that
is a repository path must be a file or a directory. A backtick that is a
``kazmax`` module, or a module plus an attribute, must import.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = (
    ROOT / "AGENTS.md",
    ROOT / "docs" / "06-architecture.md",
    ROOT / "docs" / "07-conventions.md",
    ROOT / "docs" / "10-developer-guide.md",
    ROOT / "docs" / "10-developer-guide.ar.md",
)
_TICK = re.compile(r"`([^`\n]+)`")
_PATH = re.compile(r"^(?:src|docs|tests|scripts|deploy|templates)/[A-Za-z0-9_./-]+$")
_MODULE = re.compile(r"^kazmax(?:\.[A-Za-z_][A-Za-z0-9_]*)+$")
_LINK = re.compile(r"\(((?:\.\./)?(?:src|docs|tests|scripts|deploy|templates)/[^)\s]+)\)")
_FENCE = re.compile(r"```python runnable\n(.*?)```", re.DOTALL)


def _tokens() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in DOCS:
        text = path.read_text(encoding="utf-8")
        where = path.relative_to(ROOT).as_posix()
        for token in _TICK.findall(text):
            found.append((where, token.strip()))
        for link in _LINK.findall(text):
            found.append((where, link.removeprefix("../")))
    return found


def _path_ok(token: str) -> bool:
    return (ROOT / token).exists()


def _module_ok(token: str) -> bool:
    parts = token.split(".")
    for cut in range(len(parts), 0, -1):
        name = ".".join(parts[:cut])
        try:
            obj = importlib.import_module(name)
        except ImportError:
            continue
        for attr in parts[cut:]:
            if not hasattr(obj, attr):
                return False
            obj = getattr(obj, attr)
        return True
    return False


def test_the_guide_names_every_networkport_parameter_and_outbound_field() -> None:
    """Both guides list NetworkPort parameters and OutboundRequest fields."""
    import inspect
    from dataclasses import fields

    from kazmax.modules.conversations.ports import NetworkPort
    from kazmax.modules.security.ports import OutboundRequest

    guides = [
        (ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8"),
        (ROOT / "docs" / "10-developer-guide.ar.md").read_text(encoding="utf-8"),
    ]
    for name in sorted(NetworkPort.__abstractmethods__):
        params = inspect.signature(getattr(NetworkPort, name)).parameters
        for guide in guides:
            assert name in guide, name
            for param in params:
                if param == "self":
                    continue
                assert param in guide, (name, param)
    for item in fields(OutboundRequest):
        for guide in guides:
            assert item.name in guide, item.name
    from kazmax.kernel.effects import EffectResult
    from kazmax.modules.conversations.ports import (
        FloorVerdict, NetworkCapabilities, ProposedAction,
    )
    for cls in (FloorVerdict, ProposedAction, NetworkCapabilities, EffectResult):
        for item in fields(cls):
            for guide in guides:
                assert item.name in guide, (cls.__name__, item.name)


def test_guide_examples_run_and_come_from_the_templates() -> None:
    """Each runnable Python fence is copied from a starter and runs."""
    bodies = [
        path.read_text(encoding="utf-8")
        for path in (ROOT / "templates").rglob("*.py")
    ]
    for guide in (ROOT / "docs" / "10-developer-guide.md",
                  ROOT / "docs" / "10-developer-guide.ar.md"):
        blocks = _FENCE.findall(guide.read_text(encoding="utf-8"))
        assert blocks, guide.name
        for block in blocks:
            assert any(block in body for body in bodies), block[:60]
            exec(block, {"__name__": "guide_example"})


def test_doc_paths_and_module_paths_exist() -> None:
    missing = []
    for where, token in _tokens():
        if _PATH.fullmatch(token) and not _path_ok(token):
            missing.append(f"{where}: {token}")
        elif _MODULE.fullmatch(token) and not _module_ok(token):
            missing.append(f"{where}: {token}")
    assert missing == []
