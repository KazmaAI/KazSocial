"""The X ports' rules, and the X part of the option catalogue."""

from __future__ import annotations

import ast
import dataclasses
import inspect
import re
import socket
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

import kazmax.modules.networks.x.ports as x_ports
from kazmax.options.anchors import ID_PATTERN, problems
from kazmax.modules.networks.x.options import OPTIONS
from kazmax.kernel.base import Port, is_tenantless

ARCHITECTURE = Path(__file__).resolve().parents[1] / "docs" / "06-architecture.md"
PREFIXES = (
    "x.account.", "x.auth.", "x.api.", "x.workflow.", "x.sim.", "x.network", "x.quota_used",
)
#: Port methods that run before any organisation is known. A new one is a decision.
TENANTLESS = {
    "XApiPort.openapi_spec", "XAuthPort.parse_callback", "XAuthPort.attempt_tenant",
    "XWebhookPort.answer_crc", "XWebhookPort.verify_signature", "XWebhookPort.parse_events",
    "XAccountRecordsPort.route_x_user", "XAccountRecordsPort.auth_attempt_by_state",
}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("X tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _ports() -> list[type[Port]]:
    return [obj for obj in vars(x_ports).values()
            if inspect.isclass(obj) and issubclass(obj, Port) and obj is not Port]


def _architecture_x_tables() -> set[str]:
    """The X tables named in the data model of docs/06-architecture.md."""
    text = ARCHITECTURE.read_text(encoding="utf-8")
    model = text[text.index("## Data model"):]
    for line in model.splitlines():
        if line.startswith("| X |"):
            return set(re.findall(r"`(x_[a-z_]+)`", line))
    raise AssertionError("the data model has no X row")


# -- ports -----------------------------------------------------------------


def test_every_port_method_is_async_and_takes_ctx_first() -> None:
    tenantless = set()
    for port in _ports():
        assert port.__abstractmethods__, port.__name__
        for name in port.__abstractmethods__:
            func = getattr(port, name)
            assert inspect.iscoroutinefunction(func), f"{port.__name__}.{name}"
            params = list(inspect.signature(func).parameters.values())
            if is_tenantless(func):
                tenantless.add(f"{port.__name__}.{name}")
                assert all(p.name != "ctx" for p in params), f"{port.__name__}.{name}"
            else:
                where = f"{port.__name__}.{name}"
                assert params[1].name == "ctx" and params[1].annotation == "Context", where
    assert tenantless == TENANTLESS


def test_value_types_are_frozen_with_slots() -> None:
    for obj in vars(x_ports).values():
        if inspect.isclass(obj) and dataclasses.is_dataclass(obj) and obj.__module__ == x_ports.__name__:
            params = obj.__dataclass_params__  # type: ignore[attr-defined]
            assert params.frozen, obj.__name__
            assert "__slots__" in vars(obj), obj.__name__


def test_typed_ids_wrap_uuid_and_x_refs_wrap_str() -> None:
    for name, obj in vars(x_ports).items():
        supertype = getattr(obj, "__supertype__", None)
        if supertype is None:
            continue
        if name.endswith("Id"):
            assert supertype is UUID, name
        elif name.endswith(("Ref", "Key")):
            assert supertype is str, name


def test_weighted_length_reports_what_remains() -> None:
    assert x_ports.XTextLength(weighted=250, maximum=280, valid=True).remaining == 30


def test_ports_import_only_the_core_and_ports() -> None:
    tree = ast.parse(Path(x_ports.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("kazmax"):
            module_port = node.module.startswith("kazmax.modules.") and node.module.endswith(".ports")
            assert node.module.startswith(("kazmax.kernel", "kazmax.ports")) or module_port, node.module


# -- options ---------------------------------------------------------------


def test_option_ids_are_unique_dotted_and_use_only_x_prefixes() -> None:
    ids = [opt.id for opt in OPTIONS]
    assert len(ids) == len(set(ids))
    for opt in OPTIONS:
        assert ID_PATTERN.fullmatch(opt.id), opt.id
        assert opt.id.startswith(PREFIXES), f"{opt.id} uses another part's prefix"
        assert opt.area == "networks.x", opt.id


def test_titles_are_bilingual_and_not_copied() -> None:
    for opt in OPTIONS:
        assert opt.title.ar.strip() != opt.title.en.strip(), opt.id


def test_only_table_anchors_wait_for_the_migrations() -> None:
    assert [p for p in problems(OPTIONS) if "table " not in p] == []


def test_table_options_are_exactly_the_x_tables_of_the_data_model() -> None:
    tables = {opt.anchor.partition(":")[2] for opt in OPTIONS if opt.anchor.startswith("table:")}
    assert tables == _architecture_x_tables()
    assert len(tables) == 37


def test_table_anchors_resolve_against_the_data_model() -> None:
    # Until the platform's migrations land, check table anchors against the data model instead.
    assert problems(OPTIONS, tables=frozenset(_architecture_x_tables())) == []


def test_table_check_catches_an_unknown_table() -> None:
    # Negative control: a table missing from the data model is reported.
    tables = frozenset(_architecture_x_tables() - {"x_publications"})
    found = problems(OPTIONS, tables=tables)
    assert len(found) == 1 and "x_publications" in found[0]


def test_requires_name_declared_x_options() -> None:
    ids = {opt.id for opt in OPTIONS}
    for opt in OPTIONS:
        assert set(opt.requires) <= ids, opt.id


def test_every_py_anchor_resolves_to_x_code() -> None:
    allowed = ("py:kazmax.modules.networks.x.ports:", "py:kazmax.modules.networks.x.adapters.",
               "py:kazmax.modules.networks.x.services.",
               "py:kazmax.modules.networks.x.options:",
               "py:kazmax.modules.networks.x.kinds:")
    for opt in OPTIONS:
        if opt.anchor.startswith("py:"):
            assert opt.anchor.startswith(allowed), opt.anchor


def _count(kind: str) -> int:
    return sum(1 for opt in OPTIONS if opt.anchor.startswith(kind))


def test_catalogue_counts() -> None:
    counts: dict[str, Any] = {"xop": _count("xop:"), "table": _count("table:"), "py": _count("py:")}
    assert counts["xop"] == 276
    assert counts["table"] == 37
    assert counts["py"] >= 300


def test_x_network_its_trigger_its_floors_and_its_quota_are_registered() -> None:
    """x.network is the id. A bare x is not. The quota metric is not shared."""
    from kazmax.kernel.loader import find_builtin
    from kazmax.kernel.registry import RegistryKind, build_registries

    reg = build_registries(find_builtin())
    assert reg.get(RegistryKind.NETWORKS, "x.network").module == "networks.x"
    assert "x" not in reg.ids(RegistryKind.NETWORKS)
    assert reg.get(RegistryKind.FLOW_TRIGGERS, "x.summon").module == "networks.x"
    assert reg.get(RegistryKind.METRICS, "x.quota_used").module == "networks.x"
    assert reg.ids(RegistryKind.FLOORS) == (
        "x.floor.automated_label",
        "x.floor.engaged_first",
        "x.floor.no_impersonation",
        "x.floor.no_sensitive_event",
        "x.floor.no_uninvited_mention",
        "x.floor.one_reply",
        "x.floor.private_after_contact",
        "x.floor.show_before_send",
        "x.floor.user_initiated_follow",
        "x.floor.user_initiated_like",
        "x.floor.user_initiated_list",
    )


#: Each rule in docs/08 that limits an outward action, and the floor that enforces it.
_ACTION_FLOORS = (
    ("Reply automatically only to people who engaged first", "x.floor.engaged_first"),
    ("at most one reply per interaction", "x.floor.one_reply"),
    ("No automatic replies to random users", "x.floor.engaged_first"),
    ("no uninvited mentions", "x.floor.no_uninvited_mention"),
    ("DMs only after the person wrote first", "x.floor.private_after_contact"),
    ("Label the account as automated", "x.floor.automated_label"),
    ("Likes, follows and list changes", "x.floor.user_initiated_like"),
    ("Likes, follows and list changes", "x.floor.user_initiated_follow"),
    ("Likes, follows and list changes", "x.floor.user_initiated_list"),
    ("Show the person the exact text", "x.floor.show_before_send"),
    ("does not impersonate a person", "x.floor.no_impersonation"),
    ("Do not track, alert on or monitor a protest", "x.floor.no_sensitive_event"),
    ("A message to a new follower who did not write first", "x.floor.private_after_contact"),
)


def test_every_outward_x_rule_has_a_floor() -> None:
    """Every action-limiting rule in docs/08 names a registered floor."""
    from kazmax.kernel.loader import find_builtin
    from kazmax.kernel.registry import RegistryKind, build_registries

    doc = Path(__file__).resolve().parents[1] / "docs" / "08-modules.md"
    section = doc.read_text(encoding="utf-8").split("### X's rules as floors", 1)[1]
    section = section.split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| ") and "---" not in line]
    rows = rows[1:]
    for rule, floor in _ACTION_FLOORS:
        match = [row for row in rows if rule in row]
        assert match, rule
        assert floor in match[0], rule
    registered = set(build_registries(find_builtin()).ids(RegistryKind.FLOORS))
    assert registered == {floor for _, floor in _ACTION_FLOORS}
