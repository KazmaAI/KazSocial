"""Reading a module's migrations: its files, the tables they create and the text of each table.

The legacy copy of :func:`table_bodies` in ``kazmax.options.gates`` goes away
when ``kazmax.options`` folds into the kernel (docs/08-modules.md, step 3).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

MIGRATIONS_DIR: Final = "migrations"

_CREATE_TABLE = re.compile(
    r"create\s+table\s+(?:if\s+not\s+exists\s+)?([a-z_][a-z0-9_]*)\s*\(", re.IGNORECASE)


def migration_files(module_path: Path) -> tuple[Path, ...]:
    """The module's ``.sql`` migrations, sorted by name."""
    folder = module_path / MIGRATIONS_DIR
    return tuple(sorted(folder.glob("*.sql"))) if folder.is_dir() else ()


def module_sql(module_path: Path) -> str:
    """Every migration of the module, in order, as one text."""
    return "\n".join(p.read_text(encoding="utf-8") for p in migration_files(module_path))


def table_bodies(sql: str) -> dict[str, str]:
    """Table name (lower case) -> the text between its parentheses."""
    out = {}
    for match in _CREATE_TABLE.finditer(sql):
        depth, i = 1, match.end()
        while depth and i < len(sql):
            depth += {"(": 1, ")": -1}.get(sql[i], 0)
            i += 1
        out[match.group(1).lower()] = sql[match.end(): i - 1]
    return out
