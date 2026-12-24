"""A network or a channel module can be checked, and the product loads without one of them."""

from __future__ import annotations

import pytest

from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.registry import build_registries
from kazsocial.modules.storage.services.migrations import discover
from kazsocial.testing.channel import problems as channel_problems
from kazsocial.testing.network import problems as network_problems
from test_schema_postgres import apply_sql, fresh_schema

_NETWORKS = ("networks.x", "networks.instagram", "networks.whatsapp", "networks.messenger")


def test_every_network_module_matches_the_contract() -> None:
    installed = find_builtin()
    by_id = {module.id: module for module in installed}
    for module_id in _NETWORKS:
        assert network_problems(by_id[module_id], installed) == []


def test_the_channels_module_matches_the_contract() -> None:
    installed = find_builtin()
    module = next(item for item in installed if item.id == "channels")
    assert channel_problems(module, installed) == []


@pytest.mark.parametrize(
    ("module_id", "dependents"),
    [
        ("networks.x", frozenset()),
        ("networks.instagram", frozenset()),
        ("networks.whatsapp", frozenset()),
        ("networks.messenger", frozenset()),
        ("channels", frozenset({"networks.x", "runtime"})),
    ],
)
def test_removing_a_module_leaves_the_rest(module_id: str, dependents: frozenset[str]) -> None:
    """The named module, and only the modules that require it, leave the install.

    The rest build their registries and their schema applies.
    """
    installed = find_builtin()
    direct = {module.id for module in installed if module_id in module.manifest.requires}
    assert direct == set(dependents)
    rest = tuple(module for module in installed if module.id not in {module_id, *dependents})
    build_registries(rest)
    fresh_schema()
    for migration in discover(modules=rest):
        apply_sql(migration.path.read_text(encoding="utf-8"))
