"""Registries: what modules declare (options, events, permissions and so on), and who owns each table."""

from __future__ import annotations

import pytest
from conftest import SampleTree

from types import SimpleNamespace

from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import (
    RegistryKind, build_registries, registries_at_start, registry_problems, require, table_owners,
)

EVENTS = '''"""Events."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("memory.fact_added", B("Fact added", "أُضيفت معلومة")),
    Declaration("memory.forgotten", B("Forgotten", "نُسيت")),
)
'''

KINDS = '''"""Kinds."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

NETWORKS = (Declaration("x.network", B("X", "إكس")),)
FLOW_TRIGGERS = (Declaration("x.summon", B("A summon", "استدعاء")),)
'''


def test_declarations_are_collected_by_kind_with_their_module(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"events.py": EVENTS})
    sample_tree.add("networks.x", layer=6, extra='prefixes = ["x."]\n', files={"kinds.py": KINDS})
    reg = build_registries(sample_tree.modules())
    assert reg.ids(RegistryKind.EVENTS) == ("memory.fact_added", "memory.forgotten")
    assert reg.ids(RegistryKind.NETWORKS) == ("x.network",)
    trigger = reg.get(RegistryKind.FLOW_TRIGGERS, "x.summon")
    assert trigger.module == "networks.x"
    assert trigger.value.title.ar == "استدعاء"
    assert reg.ids(RegistryKind.PERMISSIONS) == ()


def test_metrics_are_collected_as_their_own_kind(sample_tree: SampleTree) -> None:
    body = '''"""Kinds."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

METRICS = (Declaration("analytics.impressions", B("Impressions", "مرات الظهور")),)
'''
    sample_tree.add("analytics", layer=5, files={"kinds.py": body})
    reg = build_registries(sample_tree.modules())
    metric = reg.get(RegistryKind.METRICS, "analytics.impressions")
    assert metric.module == "analytics"
    assert metric.value.title.ar == "مرات الظهور"
    assert reg.ids(RegistryKind.FLOW_TRIGGERS) == ()


def test_a_module_with_no_declaration_files_declares_nothing(sample_tree: SampleTree) -> None:
    sample_tree.add("memory")
    reg = build_registries(sample_tree.modules())
    assert all(reg.ids(kind) == () for kind in RegistryKind)


def _problems(sample_tree: SampleTree, legacy: dict[RegistryKind, frozenset[str]] | None = None) -> list[str]:
    return registry_problems(sample_tree.modules(), legacy or {})


def test_an_id_outside_the_module_prefixes_is_a_problem(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"events.py": EVENTS.replace("memory.forgotten", "audience.forgotten")})
    found = _problems(sample_tree)
    assert found == ["memory: events id 'audience.forgotten' is not under its prefixes memory."]


def test_the_same_id_in_two_modules_is_a_problem(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"events.py": EVENTS})
    sample_tree.add("recall", extra='prefixes = ["recall.", "memory.facts."]\n',
                    files={"events.py": EVENTS.replace("memory.forgotten", "recall.done")})
    found = _problems(sample_tree)
    assert "events id 'memory.fact_added' is declared by memory and recall" in found
    assert "recall: events id 'memory.fact_added' is not under its prefixes recall., memory.facts." in found
    assert "prefixes overlap: memory. (memory) and memory.facts. (recall)" in found


def test_an_id_already_declared_outside_the_modules_is_a_problem(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"events.py": EVENTS})
    found = _problems(sample_tree, {RegistryKind.EVENTS: frozenset({"memory.forgotten"})})
    assert found == ["memory: events id 'memory.forgotten' is already declared outside the modules"]


def test_a_malformed_declaration_is_a_problem(sample_tree: SampleTree) -> None:
    body = ('"""Events."""\n\nfrom __future__ import annotations\n\n'
            'from kazsocial.kernel.registry import Declaration\n\n'
            'EVENTS = ("memory.plain_text", object())\n')
    sample_tree.add("memory", files={"events.py": body, "permissions.py": '"""No list."""\n'})
    found = _problems(sample_tree)
    assert "memory: events entry 0 has no text id and English and Arabic title" in found
    assert "memory: events entry 1 has no text id and English and Arabic title" in found
    assert "memory: permissions.py has no tuple PERMISSIONS" in found


def test_a_malformed_id_is_a_problem(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"events.py": EVENTS.replace("memory.forgotten", "memory.Forgotten")})
    assert _problems(sample_tree) == ["memory: events id 'memory.Forgotten' is not dotted lowercase"]


def test_problems_stop_the_registries_from_being_built(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"events.py": EVENTS.replace("memory.forgotten", "audience.forgotten")})
    with pytest.raises(ConfigError):
        build_registries(sample_tree.modules())


def test_each_table_has_the_module_that_creates_it(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"migrations/0001_memory.sql":
                                     "create table memory_facts (id uuid primary key);\n"
                                     "CREATE TABLE IF NOT EXISTS memory_episodes (id uuid);\n"})
    sample_tree.add("conversations", layer=3, files={"migrations/0001_people.sql":
                                                     "create table conversations_people (id uuid);\n"})
    assert table_owners(sample_tree.modules()) == {
        "memory_facts": "memory", "memory_episodes": "memory", "conversations_people": "conversations"}


def test_a_module_outside_the_repository_is_accepted(tmp_path, monkeypatch) -> None:
    """An entry point in ``kazsocial.modules`` is read like a built-in module.

    Until profiles exist, every installed module is enabled. One that is
    installed and turned off is refused. Nothing is read from a process-wide
    cache of the built-in list.
    """
    monkeypatch.syspath_prepend(str(tmp_path))
    folder = tmp_path / "outside_net"
    folder.mkdir()
    (folder / "__init__.py").write_text('"""Outside."""\n', encoding="utf-8")
    (folder / "module.toml").write_text(
        'id = "outside"\nversion = "0.1.0"\ntitle_en = "Outside"\ntitle_ar = "خارج"\n'
        'layer = 6\nkernel = ">=0.1,<1"\n',
        encoding="utf-8",
    )
    (folder / "kinds.py").write_text(
        '"""Kinds."""\nfrom kazsocial.kernel.i18n import Bilingual as B\n'
        'from kazsocial.kernel.registry import Declaration\n'
        'NETWORKS = (Declaration("outside.network", B("Outside", "خارج")),)\n'
        'ACTION_KINDS = (Declaration("outside.publish", B("Publish", "نشر")),)\n'
        'TOOLS = (Declaration("outside.tool.read", B("Read", "قراءة")),)\n',
        encoding="utf-8",
    )
    # The action kind needs the option that owns it. Startup refuses a kind with none.
    (folder / "options.py").write_text(
        '"""Options."""\nfrom kazsocial.kernel.i18n import Bilingual as B\n'
        'from kazsocial.kernel.options import Option\n'
        'OPTIONS = (\n'
        '    Option("outside.tool.read", "outside", B("Read", "قراءة"), '
        '"py:outside_net.kinds:TOOLS"),\n'
        '    Option("outside.publish", "outside", B("Publish", "نشر"), '
        '"py:outside_net.kinds:ACTION_KINDS", action="outside.publish"),\n'
        ')\n',
        encoding="utf-8",
    )
    modules = find_modules(
        tmp_path / "absent", "absent", [SimpleNamespace(name="outside", value="outside_net")])
    registries = registries_at_start(modules)
    require(registries, RegistryKind.NETWORKS, "outside.network",
            message="no", reason="unregistered_network")
    require(registries, RegistryKind.ACTION_KINDS, "outside.publish",
            message="no", reason="unregistered_action")
    from kazsocial.modules.governor.kinds import require_tool

    require_tool(registries, "outside.tool.read")
    turned_off = registries_at_start(modules, enabled=frozenset())
    with pytest.raises(RefusedBeforeEffect):
        require(turned_off, RegistryKind.NETWORKS, "outside.network",
                message="no", reason="unregistered_network")
    with pytest.raises(ConfigError):
        require(None, RegistryKind.NETWORKS, "outside.network",
                message="no", reason="unregistered_network")
