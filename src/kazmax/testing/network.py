"""Check one public-network module against the contract."""

from __future__ import annotations

from collections.abc import Sequence

from kazmax.kernel.loader import ModuleInfo
from kazmax.modules.conversations.ports import NetworkPort
from kazmax.testing.support import (
    adapter_subclasses,
    has_deletion_handler,
    interaction_kinds,
    private_kind_inserts,
    shared_problems,
)


def problems(module: ModuleInfo, installed: Sequence[ModuleInfo] | None = None) -> list[str]:
    """Problems in *module*. *installed* defaults to the built-in modules.

    The check covers the manifest, ids and prefixes, floors, titles in both
    languages, the NetworkPort signatures, tables and row security, the
    deletion handler, private kinds, records, imports and NotWired behaviour.
    """
    from kazmax.kernel.loader import find_builtin
    from kazmax.kernel.registry import RegistryKind, declarations

    installed = tuple(find_builtin() if installed is None else installed)
    out = shared_problems(module, installed)
    if not adapter_subclasses(module, NetworkPort):
        out.append(f"{module.id}: no adapter implements NetworkPort")
    if not has_deletion_handler(module):
        out.append(f"{module.id}: no on_network_deletion")
    declared, read_problems = declarations(module)
    out.extend(f"{module.id}: {item}" for item in read_problems)
    if not any(kind is RegistryKind.NETWORKS for kind, _item in declared):
        out.append(f"{module.id}: no network id")
    if not any(kind is RegistryKind.FLOORS for kind, _item in declared):
        out.append(f"{module.id}: no floors")
    kinds = interaction_kinds(module)
    for kind in sorted(private_kind_inserts(module) - kinds):
        out.append(f"{module.id}: private kind {kind} is not an interaction kind")
    return sorted(out)
