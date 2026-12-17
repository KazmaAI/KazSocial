"""A module other than networks.x does not name an X idea in a closed list.

Shared words are not X ideas: post, reply, like, follow, delete, block, mute,
pin, bookmark, thread, poll, quote, account, chat. An X idea is a token such
as ``x_account``, ``tweet``, ``cashtag``, ``dm_event`` or ``community_note``.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "kazmax"

# (path relative to the repository, token, the step that removes it).
# These are not enum values, check constraints or columns.
KEPT_UNTIL = (
    ("src/kazmax/ui/pages.py", "x_accounts", "step 8"),
    ("src/kazmax/api/resources.py", "x_account_details", "step 8"),
    ("src/kazmax/events/catalog.py", "x_account.connected", "step 8"),
    ("src/kazmax/modules/channels/notifications.py", "x_account_id", "step 8"),
    ("src/kazmax/modules/tenancy/services/permissions.py", "x_account.view", "step 8"),
    ("src/kazmax/config/flags.py", "community_notes", "step 8"),
    ("src/kazmax/modules/observability/ports.py", "privacy.x_compliance_failed", "step 8"),
    ("src/kazmax/modules/channels/notifiers/store_postgres.py", "x_account_id", "step 8"),
    ("src/kazmax/modules/metering/services/service.py", "x_account_id", "step 8"),
    ("src/kazmax/modules/scheduling/services/campaigns.py", "x_account_id", "step 8"),
    ("src/kazmax/options/anchors.py", "X_OPERATIONS", "step 8"),
    ("src/kazmax/options/anchors.py", "x_operation_ids", "step 8"),
    ("src/kazmax/ui/pages.py", "x_compliance", "step 8"),
    ("src/kazmax/ui/pages.py", "x_account", "step 8"),
    ("src/kazmax/ui/pages.py", "x_quota", "step 8"),
    ("src/kazmax/ui/pages.py", "x_apps", "step 8"),
)

_SCAN = ("modules", "kernel", "ports", "options", "ui", "api")
_IDEA = re.compile(
    r"(^|_)(x_[a-z0-9_]+|tweets?|twitter|cashtag|community_notes?|dm_event|move_to_dm)($|_)"
)
_COLUMN = re.compile(
    r"^\s*([a-z_][a-z0-9_]*)\s+"
    r"(uuid|text|boolean|integer|bigint|smallint|jsonb|json|timestamptz|timestamp|"
    r"bytea|date|numeric|double|real|varchar|char)\b",
    re.IGNORECASE,
)
_CHECK_IN = re.compile(
    r"\bcheck\s*\((?:[^()']|'[^']*')*?in\s*\(([^()]*)\)",
    re.IGNORECASE | re.DOTALL,
)
_QUOTED = re.compile(r"'([^']*)'")
_SKIP_LINE = re.compile(r"^\s*(constraint|primary|foreign|unique|check|exclude)\b", re.IGNORECASE)


def _x_idea(token: str) -> bool:
    return _IDEA.search(token.lower()) is not None


def _sources() -> list[Path]:
    found: list[Path] = []
    for name in _SCAN:
        root = SRC / name
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if "networks" in path.parts and "x" in path.parts:
                continue
            if path.suffix in {".py", ".sql"} and path.is_file():
                found.append(path)
    return found


def _enum_hits(path: Path, text: str) -> list[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [f"{path}: does not parse"]
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [
            (base.id if isinstance(base, ast.Name) else base.attr)
            for base in node.bases
            if isinstance(base, (ast.Name, ast.Attribute))
        ]
        if "StrEnum" not in bases:
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.Assign) or not isinstance(stmt.value, ast.Constant):
                continue
            if not isinstance(stmt.value.value, str):
                continue
            names = [target.id for target in stmt.targets if isinstance(target, ast.Name)]
            for token in (*names, stmt.value.value):
                if _x_idea(token):
                    where = path.relative_to(ROOT).as_posix()
                    hits.append(f"{where}:{stmt.lineno} enum {node.name} names {token}")
    return hits


def _sql_hits(path: Path, text: str) -> list[str]:
    where = path.relative_to(ROOT).as_posix()
    hits: list[str] = []
    for match in _CHECK_IN.finditer(text):
        for quoted in _QUOTED.findall(match.group(1)):
            if _x_idea(quoted):
                hits.append(f"{where} check names {quoted}")
    for table in re.finditer(
        r"create\s+table\s+(?:if\s+not\s+exists\s+)?[a-z_][a-z0-9_]*\s*\((.*?)\)\s*;",
        text,
        re.IGNORECASE | re.DOTALL,
    ):
        for line in table.group(1).splitlines():
            if _SKIP_LINE.match(line):
                continue
            column = _COLUMN.match(line)
            if column and _x_idea(column.group(1)):
                hits.append(f"{where} column {column.group(1)}")
    return hits


def _kept(path: Path, token: str) -> bool:
    try:
        relative = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return False
    return any(relative == item[0] and token == item[1] for item in KEPT_UNTIL)


def _identifier_hits(path: Path, text: str) -> list[str]:
    """Python names, not only enum values. A field such as ``x_user_id`` is a name."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    where = path.relative_to(ROOT).as_posix() if path.is_absolute() else path.as_posix()
    hits: list[str] = []
    for node in ast.walk(tree):
        tokens: list[tuple[str, int]] = []
        if isinstance(node, ast.arg):
            tokens.append((node.arg, node.lineno))
        elif isinstance(node, ast.Name):
            tokens.append((node.id, node.lineno))
        elif isinstance(node, ast.Attribute):
            tokens.append((node.attr, node.lineno))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            tokens.append((node.target.id, node.lineno))
        for token, line in tokens:
            if _x_idea(token) and not _kept(path, token):
                hits.append(f"{where}:{line} name {token}")
    return hits


def x_names() -> list[str]:
    """Enum values, Python names, check-constraint literals and columns that name an X idea."""
    hits: list[str] = []
    for path in _sources():
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            hits.extend(_enum_hits(path, text))
            hits.extend(_identifier_hits(path, text))
        else:
            hits.extend(_sql_hits(path, text))
    return sorted(set(hits))


def test_no_module_below_networks_x_names_x_in_a_closed_list() -> None:
    assert x_names() == []


def test_the_checker_catches_an_x_enum_and_a_check() -> None:
    enum = "class Kind(StrEnum):\n    X_POST = 'x_post'\n"
    assert any("x_post" in hit for hit in _enum_hits(ROOT / "sample.py", enum))
    sql = "create table t (kind text check (kind in ('dm_event', 'note')));\n"
    assert any("dm_event" in hit for hit in _sql_hits(ROOT / "sample.sql", sql))
    shared = "class Kind(StrEnum):\n    REPLY = 'reply'\n"
    assert _enum_hits(ROOT / "sample.py", shared) == []


def test_kept_x_names_stay_until_their_step() -> None:
    """Pages, routes, token shapes and id fields stay until the step named above."""
    for relative, token, step in KEPT_UNTIL:
        assert step.startswith("step ")
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert token in text, relative
