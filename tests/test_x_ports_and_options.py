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

import kazsocial.modules.networks.x.ports as x_ports
from kazsocial.options.anchors import ID_PATTERN, problems
from kazsocial.modules.networks.x.options import OPTIONS
from kazsocial.kernel.base import Port, is_tenantless

ARCHITECTURE = Path(__file__).resolve().parents[1] / "docs" / "06-architecture.md"
PREFIXES = (
    "x.account.", "x.auth.", "x.api.", "x.workflow.", "x.sim.", "x.network", "x.quota_used",
    "x.tool.", "x.approval.",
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
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("kazsocial"):
            module_port = node.module.startswith("kazsocial.modules.") and node.module.endswith(".ports")
            assert node.module.startswith(("kazsocial.kernel", "kazsocial.ports")) or module_port, node.module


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
    # x_list_members and x_follow_snapshots are gone. The three quota tables
    # (entries, policies, reads) are in the data model with the ledger.
    assert len(tables) == 30


def test_table_anchors_resolve_against_the_data_model() -> None:
    # Until the platform's migrations land, check table anchors against the data model instead.
    assert problems(OPTIONS, tables=frozenset(_architecture_x_tables())) == []


def test_table_check_catches_an_unknown_table() -> None:
    # Negative control: a table missing from the data model is reported.
    tables = frozenset(_architecture_x_tables() - {"x_threads"})
    found = problems(OPTIONS, tables=tables)
    assert len(found) == 1 and "x_threads" in found[0]


def test_requires_name_declared_x_options() -> None:
    ids = {opt.id for opt in OPTIONS}
    for opt in OPTIONS:
        assert set(opt.requires) <= ids, opt.id


def test_every_py_anchor_resolves_to_x_code() -> None:
    allowed = ("py:kazsocial.modules.networks.x.ports:", "py:kazsocial.modules.networks.x.adapters.",
               "py:kazsocial.modules.networks.x.services.",
               "py:kazsocial.modules.networks.x.options:",
               "py:kazsocial.modules.networks.x.kinds:",
               "py:kazsocial.modules.networks.x.tools.")
    for opt in OPTIONS:
        if opt.anchor.startswith("py:"):
            assert opt.anchor.startswith(allowed), opt.anchor


def _count(kind: str) -> int:
    return sum(1 for opt in OPTIONS if opt.anchor.startswith(kind))


def test_catalogue_counts() -> None:
    counts: dict[str, Any] = {"xop": _count("xop:"), "table": _count("table:"), "py": _count("py:")}
    assert counts["xop"] == 276
    # x_list_members and x_follow_snapshots are gone. The three quota tables
    # (entries, policies, reads) are in the data model with the ledger.
    assert counts["table"] == 30
    # 7 Python options left X for conversations and flows. Two more left in 10f:
    # competitor_snapshot and lists.sync. The floor is the old floor minus those two.
    assert counts["py"] >= 271


def test_x_network_its_trigger_its_floors_and_its_quota_are_registered() -> None:
    """x.network is the id. A bare x is not. The quota metric is not shared."""
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.registry import RegistryKind, build_registries

    reg = build_registries(find_builtin())
    assert reg.get(RegistryKind.NETWORKS, "x.network").module == "networks.x"
    assert "x" not in reg.ids(RegistryKind.NETWORKS)
    assert reg.get(RegistryKind.FLOW_TRIGGERS, "x.summon").module == "networks.x"
    assert reg.get(RegistryKind.METRICS, "x.quota_used").module == "networks.x"
    # Other modules register floors of their own. These stay registered.
    x_floors = {
        "conversations.floor.private_opt_out",
        "conversations.floor.reply_window",
        "x.floor.automated_label",
        "x.floor.engaged_first",
        "x.floor.no_impersonation",
        "x.floor.no_sensitive_event",
        "x.floor.no_uninvited_mention",
        "x.floor.one_reply",
        "x.floor.private_after_contact",
        "x.floor.show_before_send",
        "x.floor.user_initiated_follow",
        "x.floor.user_initiated_hide",
        "x.floor.user_initiated_like",
        "x.floor.user_initiated_list",
    }
    assert x_floors <= set(reg.ids(RegistryKind.FLOORS))
    from kazsocial.modules.networks.x.adapters.network import _DECLARED_FLOORS
    from kazsocial.modules.networks.x.kinds import FLOORS

    assert tuple(item.id for item in FLOORS) == _DECLARED_FLOORS


#: Each rule in docs/08 that limits an outward action, and the floor that enforces it.
_ACTION_FLOORS = (
    ("Reply automatically only to people who engaged first", "x.floor.engaged_first"),
    ("at most one reply per interaction", "x.floor.one_reply"),
    ("No automatic replies to random users", "x.floor.engaged_first"),
    ("no uninvited mentions", "x.floor.no_uninvited_mention"),
    ("DMs only after the person wrote first", "x.floor.private_after_contact"),
    ("The opt-out words stop all further messages", "conversations.floor.private_opt_out"),
    ("Label the account as automated", "x.floor.automated_label"),
    ("Likes, follows and list changes", "x.floor.user_initiated_like"),
    ("Likes, follows and list changes", "x.floor.user_initiated_follow"),
    ("Likes, follows and list changes", "x.floor.user_initiated_list"),
    ("No automated hiding of replies", "x.floor.user_initiated_hide"),
    ("Show the person the exact text", "x.floor.show_before_send"),
    ("does not impersonate a person", "x.floor.no_impersonation"),
    ("Do not track, alert on or monitor a protest", "x.floor.no_sensitive_event"),
    ("A message to a new follower who did not write first", "x.floor.private_after_contact"),
)


def test_every_outward_x_rule_has_a_floor() -> None:
    """Every action-limiting rule in docs/08 names a registered floor."""
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.registry import RegistryKind, build_registries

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
    # The set grew when other networks registered floors. Every X floor stays.
    assert {floor for _, floor in _ACTION_FLOORS} <= registered


def test_the_automated_label_floor_passes_only_when_the_label_is_present() -> None:
    """Unknown and absent do not satisfy x.floor.automated_label."""
    from kazsocial.modules.networks.x.ports import XLabelState, automated_label_confirmed

    assert automated_label_confirmed(XLabelState.PRESENT)
    assert not automated_label_confirmed(XLabelState.ABSENT)
    assert not automated_label_confirmed(XLabelState.UNKNOWN)


def test_only_x_account_details_references_conv_accounts() -> None:
    """An x_ foreign key may point at conv_accounts only from x_account_details."""
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.sql import module_sql, table_bodies

    module = next(item for item in find_builtin() if item.id == "networks.x")
    sql = module_sql(module.path)
    bodies = table_bodies(sql)
    offenders = sorted(
        name for name, body in bodies.items()
        if name.startswith("x_") and name != "x_account_details"
        and "references conv_accounts" in body.lower())
    assert offenders == []
    key = "foreign key (tenant_id, id, network) references conv_accounts (tenant_id, id, network)"
    assert key in bodies["x_account_details"]
    assert sql.lower().count("references conv_accounts") == 1


def test_every_x_table_has_a_matching_record() -> None:
    """Every x_ table has a record that names it and matches its columns."""
    import dataclasses

    from kazsocial.kernel import gates
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.sql import module_sql, table_bodies

    modules = find_builtin()
    module = next(item for item in modules if item.id == "networks.x")
    tables = {name for name in table_bodies(module_sql(module.path)) if name.startswith("x_")}
    ports = __import__("kazsocial.modules.networks.x.ports", fromlist=["ports"])
    named: dict[str, str] = {}
    for cls in vars(ports).values():
        if isinstance(cls, type) and dataclasses.is_dataclass(cls) and cls.__module__ == ports.__name__:
            for table in gates._record_tables(cls):
                named[table] = cls.__name__
    problems = [item for item in gates.record_problems(modules) if item.startswith("networks.x:")]
    x_named = {name for name in named if name.startswith("x_")}
    assert problems == []
    assert sorted(tables - x_named) == []
    assert sorted(x_named - tables) == []


def test_monitor_stream_trend_and_spike_options_require_the_floor() -> None:
    """Those options say they require x.floor.no_sensitive_event."""
    note = "Requires x.floor.no_sensitive_event."
    named = {opt.id for opt in OPTIONS if note in opt.notes}
    monitors = {opt.id for opt in OPTIONS if opt.id.startswith("x.workflow.monitor.")}
    assert monitors <= named
    for required in (
        "x.workflow.table.monitors",
        "x.api.table.stream_rules",
        "x.workflow.table.trends_snapshots",
        "x.workflow.trends.snapshot",
        "x.workflow.trends.watch",
        "x.workflow.news.watch",
        "x.workflow.monitor.spike_alert",
    ):
        assert required in named, required
