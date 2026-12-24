"""Reading a module's migrations: its files, the tables they create and the text of each table.

The legacy copy of :func:`table_bodies` in ``kazsocial.options.gates`` goes away
when ``kazsocial.options`` folds into the kernel (docs/08-modules.md, step 3).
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


_DOLLAR = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")
#: A quoted text or name, a dollar quote's opening, or the start of a comment.
_TOKEN = re.compile(
    r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|(" + _DOLLAR.pattern + r")|(--[^\n]*)|(/\*)")
_BLOCK = re.compile(r"/\*|\*/")


def strip_comments(sql: str) -> str:
    """*sql* without its comments. Quoted text keeps what looks like one.

    A comment inside a dollar-quoted body is one too. Block comments nest.
    """
    out: list[str] = []
    at = 0
    while found := _TOKEN.search(sql, at):
        out.append(sql[at:found.start()])
        at = found.end()
        tag, line, block = found.groups()
        if tag is not None:
            end = sql.find(tag, at)
            end = len(sql) if end < 0 else end
            out.extend((tag, strip_comments(sql[at:end]), sql[end:end + len(tag)]))
            at = end + len(tag)
        elif block is not None:
            depth = 1
            while depth:
                mark = _BLOCK.search(sql, at)
                if mark is None:
                    at = len(sql)
                    break
                depth += 1 if mark.group() == "/*" else -1
                at = mark.end()
            out.append(" ")
        elif line is None:
            out.append(found.group())
    out.append(sql[at:])
    return "".join(out)


def module_sql(module_path: Path) -> str:
    """Every migration of the module, in order, as one text without comments."""
    return "\n".join(
        strip_comments(p.read_text(encoding="utf-8")) for p in migration_files(module_path))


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
