"""People part: the options file follows the catalogue's rules, and so does every file of the part.

* ids are dotted lowercase, unique, and use only the people part's prefixes, each in its own area;
* every anchor resolves (tables against the data model in docs/06-architecture.md);
* titles are bilingual;
* every file starts with a docstring, then ``from __future__ import annotations``;
* lines are at most 110 characters; no third-party package is imported at module top.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

import kazmax
from kazmax.kernel.i18n import Bilingual
from kazmax.options.anchors import problems
from kazmax.modules.i18n.options import OPTIONS as I18N_OPTIONS
from kazmax.options.areas.people import OPTIONS as PEOPLE_OPTIONS
from kazmax.options.model import Area, Option

#: The people options, with the language options that moved to the i18n module.
OPTIONS = (*PEOPLE_OPTIONS, *I18N_OPTIONS)

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path(kazmax.__file__).resolve().parent
PREFIX_AREAS: dict[str, frozenset[Area]] = {
    "tenancy.": frozenset({Area.TENANCY}),
    "identity.": frozenset({Area.IDENTITY}),
    "authz.": frozenset({Area.AUTHZ}),
    "approvals.": frozenset({Area.APPROVALS}),
    "channel.": frozenset({Area.CHANNELS}),
    "notify.": frozenset({Area.NOTIFICATIONS}),
    "api.": frozenset({Area.API}),
    "ui.": frozenset({Area.UI}),
    "i18n.": frozenset({Area.I18N}),
    "a11y.": frozenset({Area.ACCESSIBILITY}),
}


def _doc_tables() -> frozenset[str]:
    text = (ROOT / "docs" / "06-architecture.md").read_text(encoding="utf-8")
    section = text.split("## Data model", 1)[1].split("\n## ", 1)[0]
    return frozenset(re.findall(r"`([a-z_][a-z0-9_]*)`", section))


def _my_files() -> list[Path]:
    files = [PACKAGE / "ports" / f"{n}.py" for n in ("tenancy", "identity", "authz", "approvals", "channels",
                                                     "notifications")]
    for folder in ("adapters/identity", "adapters/channels", "adapters/notifications", "services/tenancy",
                   "services/identity", "services/approvals", "services/channels", "authz", "api",
                   "ui", "modules/i18n", "modules/i18n/services"):
        files += sorted((PACKAGE / folder).glob("*.py"))
    files.append(PACKAGE / "options" / "areas" / "people.py")
    files += sorted((ROOT / "tests").glob("test_people_*.py"))
    return files


def prefix_problems(options: tuple[Option, ...]) -> list[str]:
    out: list[str] = []
    for opt in options:
        areas = next((a for p, a in PREFIX_AREAS.items() if opt.id.startswith(p)), None)
        if areas is None:
            out.append(f"{opt.id}: not a people prefix")
        elif opt.area not in areas:
            out.append(f"{opt.id}: area {opt.area} does not match its prefix")
    return out


def test_options_count() -> None:
    assert len(OPTIONS) >= 700


def test_options_have_no_problems() -> None:
    assert problems(OPTIONS, tables=_doc_tables(), xops=frozenset()) == []


def test_options_use_people_prefixes_in_their_areas() -> None:
    assert prefix_problems(OPTIONS) == []


def test_prefix_check_negative_control() -> None:
    sample = (
        Option("memory.facts", Area.MEMORY, Bilingual("x", "س"), "py:kazmax:__name__"),
        Option("channel.telegram", Area.IDENTITY, Bilingual("x", "س"), "py:kazmax:__name__"),
    )
    assert len(prefix_problems(sample)) == 2


def test_titles_are_bilingual() -> None:
    for opt in OPTIONS:
        assert isinstance(opt.title, Bilingual), opt.id


@pytest.mark.parametrize("path", _my_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_file_rules(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    long_lines = [i for i, line in enumerate(text.splitlines(), 1) if len(line) > 110]
    assert long_lines == [], f"lines over 110 characters: {long_lines}"
    tree = ast.parse(text)
    assert isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant), "no docstring"
    second = tree.body[1]
    assert isinstance(second, ast.ImportFrom) and second.module == "__future__", "no future import"
    if path.parent.name == "tests":
        return
    for node in tree.body:
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        for module in modules:
            top = module.split(".")[0]
            assert top in ("kazmax", "__future__") or top in sys.stdlib_module_names, f"third-party: {module}"


def _namespace_entries() -> list[tuple[str, str, Bilingual]]:
    """(option id, anchor, title) of every entry of the namespaces that carry their own option."""
    from kazmax.api.contract import Sdks
    from kazmax.api.groups import ApiGroups
    from kazmax.authz.roles import BuiltinRoles
    from kazmax.modules.i18n.services.locales import FutureLocales
    from kazmax.services.channels.commands import Commands
    from kazmax.ui.accessibility import A11yRules
    from kazmax.ui.components import Components
    from kazmax.ui.features import UiFeatures
    from kazmax.ui.pages import Pages

    out: list[tuple[str, str, Bilingual]] = []
    namespaces = (BuiltinRoles, ApiGroups, Sdks, Pages, UiFeatures, Components, Commands, FutureLocales,
                  A11yRules)
    for cls in namespaces:
        for name, value in vars(cls).items():
            if name.startswith("_") or not hasattr(value, "__dataclass_fields__"):
                continue
            if cls is Sdks:
                option_id, title = f"api.sdk.{name}", value.title
            elif cls is Commands:
                option_id, title = f"channel.command.{name}", value.description
            else:
                option_id, title = value.option_id, value.title
            out.append((option_id, f"py:{cls.__module__}:{cls.__qualname__}.{name}", title))
    return out


def test_namespace_entries_match_their_options() -> None:
    by_id = {opt.id: opt for opt in OPTIONS}
    entries = _namespace_entries()
    assert len(entries) >= 250
    for option_id, anchor, title in entries:
        opt = by_id.get(option_id)
        assert opt is not None, f"{option_id} is not declared in people.py"
        assert opt.anchor == anchor, option_id
        assert opt.title == title, f"{option_id}: the title in people.py differs from its definition"


def test_i18n_follows_the_core_enums() -> None:
    from kazmax.kernel.i18n import CalendarSystem, NumeralSystem
    from kazmax.modules.i18n.services.numerals import DIGITS

    assert set(DIGITS) == set(NumeralSystem)
    by_anchor = {opt.anchor: opt for opt in OPTIONS}
    for calendar in CalendarSystem:
        assert calendar.cldr, calendar
        if calendar is not CalendarSystem.GREGORIAN:
            assert f"py:kazmax.kernel.i18n:CalendarSystem.{calendar.name}" in by_anchor, calendar
