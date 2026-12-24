"""Checks that hold the catalogue to the code and the database schema.

:func:`problems` is the one checker; ``tests/test_gates.py`` runs it on the
real catalogue and on deliberately broken samples (negative controls).
"""

from __future__ import annotations

import importlib
import json
import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from kazsocial.kernel.loader import ModuleInfo, find_builtin
from kazsocial.kernel.registry import table_owners
from kazsocial.options.model import Option, Status

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = PACKAGE_ROOT / "db" / "migrations"
_OPERATIONS = PACKAGE_ROOT / "modules" / "networks" / "x" / "adapters" / "operations.json"

ID_PATTERN = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")
_CREATE_TABLE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?([a-z_][a-z0-9_]*)", re.IGNORECASE)


@cache
def legacy_tables() -> frozenset[str]:
    """Every table the legacy migrations (``kazsocial/db/migrations``) create."""
    names: set[str] = set()
    for path in sorted(MIGRATIONS.glob("*.sql")):
        names.update(m.group(1).lower() for m in _CREATE_TABLE.finditer(path.read_text(encoding="utf-8")))
    return frozenset(names)


def schema_tables(modules: tuple[ModuleInfo, ...] | None = None) -> frozenset[str]:
    """Every table the migrations create: the legacy ones, and those of *modules* (built-in by default)."""
    modules = find_builtin() if modules is None else modules
    return legacy_tables() | frozenset(table_owners(modules))


@cache
def operation_ids() -> frozenset[str]:
    """Every operation id in the network operation list (X's operations.json)."""
    if not _OPERATIONS.exists():
        return frozenset()
    data = json.loads(_OPERATIONS.read_text(encoding="utf-8"))
    return frozenset(op["id"] for op in data["operations"])


def resolve_py(target: str) -> object:
    """The object a ``py:`` anchor names, or ``LookupError``."""
    module_name, _, qualname = target.partition(":")
    if not module_name or not qualname:
        raise LookupError(f"'{target}' is not <module>:<name>")
    try:
        obj: object = importlib.import_module(module_name)
    except ImportError as exc:
        raise LookupError(f"module {module_name} does not import ({exc.__class__.__name__})") from exc
    for part in qualname.split("."):
        if not hasattr(obj, part):
            raise LookupError(f"{module_name} has no {qualname}")
        obj = getattr(obj, part)
    return obj


def problems(
    options: Iterable[Option],
    *,
    tables: frozenset[str] | None = None,
    xops: frozenset[str] | None = None,
) -> list[str]:
    """Every way *options* break the rules; empty when they hold."""
    tables = schema_tables() if tables is None else tables
    xops = operation_ids() if xops is None else xops
    out: list[str] = []
    seen: set[str] = set()
    options = list(options)
    for opt in options:
        if not ID_PATTERN.fullmatch(opt.id):
            out.append(f"{opt.id}: the id is not dotted lowercase")
        if opt.id in seen:
            out.append(f"{opt.id}: declared twice")
        seen.add(opt.id)
        kind, _, target = opt.anchor.partition(":")
        if kind == "py":
            try:
                resolve_py(target)
            except LookupError as exc:
                out.append(f"{opt.id}: anchor {opt.anchor} does not resolve ({exc})")
        elif kind == "table":
            if target not in tables:
                out.append(f"{opt.id}: table {target} is not in the migrations")
        elif kind == "xop":
            if target not in xops:
                out.append(f"{opt.id}: X operation {target} is not in operations.json")
        else:
            out.append(f"{opt.id}: anchor kind '{kind}' is not py, table or xop")
        if opt.status not in (Status.WIRED, Status.STUB):
            out.append(f"{opt.id}: unknown status {opt.status}")
    for opt in options:
        for needed in opt.requires:
            if needed not in seen:
                out.append(f"{opt.id}: requires {needed}, which is not declared")
    return out
