"""A module other than networks.x does not name an X idea in a closed list.

Shared words are not X ideas: post, reply, like, follow, delete, block, mute,
pin, bookmark, thread, poll, quote, account, chat. An X idea is a token such
as ``x_account``, ``tweet``, ``cashtag``, ``dm_event`` or ``community_note``.

A lower module also does not put a platform name or a platform id in a string
value. A docstring is not scanned: it is not a value the program sends or
compares. A message, an id and a default are.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "kazsocial"

# (path relative to the repository, token, the step that removes it).
# Step 8 cleared this list. A later step adds a row only for a name it
# cannot rename or move yet.
# Empty. A later step adds a row only for a name it cannot rename yet.
KEPT_UNTIL: tuple[tuple[str, str, str], ...] = ()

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
_PLATFORM_ID = re.compile(
    r"(?<![A-Za-z0-9_.])((?:x|instagram|whatsapp|messenger)\.[a-z][a-z0-9_.]*)"
)
_PLATFORM_BARE = re.compile(
    r"(?<![A-Za-z0-9_.])(instagram|whatsapp|messenger)(?![A-Za-z0-9_.])"
)
_PLATFORM_NAME = re.compile(
    r"(?<![A-Za-z\u0600-\u06FF])(X|Instagram|WhatsApp|Messenger|\u0625\u0643\u0633)"
    r"(?![A-Za-z\u0600-\u06FF])"
)
_IDEA_WORD = re.compile(
    r"(?<![A-Za-z0-9])(tweets?|twitter|cashtag|community_notes?|dm_event|move_to_dm)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_SQL_WORD = re.compile(r"\b(insert|update|delete|select|values)\b", re.IGNORECASE)
_SQL_PLATFORM_ID = re.compile(
    r"(?<![A-Za-z0-9_])((?:x|instagram|whatsapp|messenger|telegram)\.[a-z][a-z0-9_.]*"
    r"|channel\.telegram)(?![A-Za-z0-9_])"
)
_SQL_PLATFORM_BARE = re.compile(
    r"(?<![A-Za-z0-9_])(instagram|whatsapp|messenger|telegram)(?![A-Za-z0-9_])"
)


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


def _lower_module(path: Path) -> bool:
    """A module under the networks layer. A network module may name its platform."""
    parts = path.parts
    return "modules" in parts and "networks" not in parts and "channels" not in parts


def _docstring_ids(tree: ast.AST) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            found.add(id(body[0].value))
    return found


def _literal_hits(path: Path, text: str) -> list[str]:
    """Platform names and ids in string values. Shared words such as reply are not hits."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [f"{path}: does not parse"]
    where = path.relative_to(ROOT).as_posix() if path.is_absolute() else path.as_posix()
    skip = _docstring_ids(tree)
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if id(node) in skip:
            continue
        tokens: list[str] = []
        tokens.extend(_PLATFORM_ID.findall(node.value))
        tokens.extend(_PLATFORM_BARE.findall(node.value))
        tokens.extend(_PLATFORM_NAME.findall(node.value))
        tokens.extend(_IDEA_WORD.findall(node.value))
        idea = _IDEA.search(node.value)
        if idea is not None:
            tokens.append(idea.group(2))
        for token in tokens:
            if _kept(path, token):
                continue
            hits.append(f"{where}:{node.lineno} string {token}")
    return hits


def _platform_owned(path: Path) -> bool:
    """A network module, or one chat app's own folder, may name its platform."""
    parts = path.parts
    if "networks" in parts:
        return True
    if "channels" not in parts:
        return False
    rest = parts[parts.index("channels") + 1:]
    if not rest:
        return False
    shared = {"adapters", "services", "migrations", "notifiers", "__pycache__"}
    if rest[0] in shared or rest[0].endswith(".py"):
        return False
    return True


def _sql_tokens(quoted: str) -> list[str]:
    tokens: list[str] = []
    tokens.extend(_SQL_PLATFORM_ID.findall(quoted))
    tokens.extend(_SQL_PLATFORM_BARE.findall(quoted))
    tokens.extend(_PLATFORM_NAME.findall(quoted))
    tokens.extend(_IDEA_WORD.findall(quoted))
    return tokens


def _python_sql_hits(path: Path, text: str) -> list[str]:
    """Platform names inside SQL string literals. A network module is not scanned."""
    if _platform_owned(path):
        return []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [f"{path}: does not parse"]
    where = path.relative_to(ROOT).as_posix() if path.is_absolute() else path.as_posix()
    skip = _docstring_ids(tree)
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if id(node) in skip or not _SQL_WORD.search(node.value):
            continue
        for token in _sql_tokens_in(node.value):
            hits.append(f"{where}:{node.lineno} sql {token}")
    return hits


def _sql_tokens_in(sql: str) -> list[str]:
    found: list[str] = []
    for quoted in _QUOTED.findall(sql):
        found.extend(_sql_tokens(quoted))
    return found


def _sql_file_hits(path: Path, text: str) -> list[str]:
    """Platform names inside string literals of a .sql file below the network modules."""
    if path.suffix != ".sql" or _platform_owned(path):
        return []
    where = path.relative_to(ROOT).as_posix() if path.is_absolute() else path.as_posix()
    hits: list[str] = []
    for token in _sql_tokens_in(text):
        hits.append(f"{where} sql {token}")
    return hits


def x_names() -> list[str]:
    """Enum values, Python names, check-constraint literals, columns and string values."""
    hits: list[str] = []
    for path in _sources():
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            hits.extend(_enum_hits(path, text))
            hits.extend(_identifier_hits(path, text))
            if _lower_module(path):
                hits.extend(_literal_hits(path, text))
            hits.extend(_python_sql_hits(path, text))
        else:
            hits.extend(_sql_hits(path, text))
            hits.extend(_sql_file_hits(path, text))
    return sorted(set(hits))


def test_no_module_below_networks_x_names_x_in_a_closed_list() -> None:
    assert x_names() == []


def test_the_checker_catches_a_platform_name_in_a_string() -> None:
    """A platform id or name in a string is a hit. The shared word reply is not."""
    sample = ROOT / "sample.py"
    assert any("x.network" in hit for hit in _literal_hits(sample, 'MESSAGE = "x.network"\n'))
    named = 'MESSAGE = "X is switched off."\n'
    assert any("string X" in hit for hit in _literal_hits(sample, named))
    assert any("tweet" in hit for hit in _literal_hits(sample, 'MESSAGE = "a tweet"\n'))
    image = 'MESSAGE = "instagram.publish.image"\n'
    assert any("instagram.publish.image" in hit for hit in _literal_hits(sample, image))
    assert _literal_hits(sample, 'MESSAGE = "reply"\n') == []
    documented = '"""x.network in a docstring."""\nMESSAGE = "reply"\n'
    assert _literal_hits(sample, documented) == []


def test_the_checker_catches_an_x_enum_and_a_check() -> None:
    enum = "class Kind(StrEnum):\n    X_POST = 'x_post'\n"
    assert any("x_post" in hit for hit in _enum_hits(ROOT / "sample.py", enum))
    sql = "create table t (kind text check (kind in ('dm_event', 'note')));\n"
    assert any("dm_event" in hit for hit in _sql_hits(ROOT / "sample.sql", sql))
    shared = "class Kind(StrEnum):\n    REPLY = 'reply'\n"
    assert _enum_hits(ROOT / "sample.py", shared) == []


def test_sql_literals_catch_a_platform_id_and_skip_a_shared_word() -> None:
    """An SQL literal names a platform. The word reply does not. A network file is out of scope."""
    named = 'SQL = "update cards set channel = \'channel.telegram\' where id = %s"\n'
    shared = ROOT / "src" / "kazsocial" / "modules" / "channels" / "services" / "desk.py"
    assert any("channel.telegram" in hit for hit in _python_sql_hits(shared, named))
    plain = 'SQL = "update cards set kind = \'reply\' where id = %s"\n'
    assert _python_sql_hits(shared, plain) == []
    prose = 'NOTE = "channel.telegram is not sql"\n'
    assert _python_sql_hits(shared, prose) == []
    network = ROOT / "src" / "kazsocial" / "modules" / "networks" / "x" / "adapters" / "network.py"
    assert _python_sql_hits(network, named) == []
    filed = ROOT / "src" / "kazsocial" / "modules" / "channels" / "migrations" / "0001_channels.sql"
    literal = "insert into t (network) values ('x.network');\n"
    assert any("x.network" in hit for hit in _sql_file_hits(filed, literal))
    assert _sql_file_hits(filed, "insert into t (kind) values ('reply');\n") == []
    own = ROOT / "src" / "kazsocial" / "modules" / "networks" / "x" / "migrations" / "0001_x_accounts.sql"
    assert _sql_file_hits(own, "insert into t (network) values ('x.network');\n") == []


def test_kept_x_names_stay_until_their_step() -> None:
    """Pages, routes, token shapes and id fields stay until the step named above."""
    for relative, token, step in KEPT_UNTIL:
        assert step.startswith("step ")
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert token in text, relative
