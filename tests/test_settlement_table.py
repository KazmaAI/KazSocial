"""The settlement table in docs/09 is honest and its test names exist.

One line per item for the three outside reviews and the four STUCK records.
A dash means no test proves that line yet. A line marked settled must name
a test.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATES = {"settled", "partly", "open", "debt", "platform-side"}
EXPECTED = (
    {f"Codex {n}" for n in range(1, 38)}
    | {f"Second {n}" for n in range(1, 41)}
    | {f"Bluesky {n}" for n in range(1, 19)}
    | {f"Slack {n}" for n in range(1, 41)}
    | {f"Mastodon {n}" for n in range(1, 24)}
    | {f"Discord {n}" for n in range(1, 24)}
    | {f"Third {n}" for n in range(1, 41)}
)


def _section() -> str:
    text = (ROOT / "docs" / "09-progress.md").read_text(encoding="utf-8")
    start = text.index("## Settlement")
    end = text.index("## Step 11 safety")
    return text[start:end]


def _rows() -> list[tuple[str, str, str, str]]:
    rows = []
    for line in _section().splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4 or cells[0] in {"Item", "---"} or set(cells[0]) == {"-"}:
            continue
        rows.append((cells[0], cells[1], cells[2], cells[3]))
    return rows


def _known_tests() -> set[str]:
    names: set[str] = set()
    for folder in ("tests", "templates", "examples"):
        for path in (ROOT / folder).rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    names.add(node.name)
    return names


def test_every_item_appears_once_with_a_known_state() -> None:
    rows = _rows()
    items = [row[0] for row in rows]
    assert len(items) == len(set(items)), "an item appears twice"
    assert set(items) == EXPECTED, (EXPECTED - set(items), set(items) - EXPECTED)
    for item, state, _evidence, _test in rows:
        assert state in STATES, (item, state)


def test_every_named_test_exists_and_a_settled_item_names_one() -> None:
    known = _known_tests()
    missing = []
    for item, state, _evidence, test in _rows():
        named = [name.strip() for name in test.split(",") if name.strip() and name.strip() != "-"]
        if state == "settled":
            assert named, f"{item} is settled but names no test"
        for name in named:
            if name not in known:
                missing.append(f"{item}: {name}")
    assert missing == []


def test_the_table_names_the_two_reviews_and_the_three_stuck_records() -> None:
    items = {row[0] for row in _rows()}
    for family in ("Codex", "Second", "Third", "Bluesky", "Slack", "Mastodon", "Discord"):
        assert any(item.startswith(family + " ") for item in items), family
    assert re.search(r"\| Second 40 \|", _section())
