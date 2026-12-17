"""Check one public-network module against the contract."""

from __future__ import annotations

import re
from collections.abc import Sequence

from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.sql import module_sql
from kazmax.modules.conversations.ports import NetworkPort
from kazmax.testing.support import (
    adapter_subclasses,
    has_deletion_handler,
    interaction_kinds,
    port_method_problems,
    private_kind_inserts,
    shared_problems,
)

_DELETION_TRIGGER = re.compile(
    r"create\s+trigger\s+\w+\b[^;]*?\bon\s+conv_network_deletions\b",
    re.IGNORECASE | re.DOTALL,
)
# "update of lifted_at" does not fire when a before trigger clears lifted_at
# and the statement only sets kind. Kind must be in the column list, or the
# trigger must fire for every column.
_UPDATE_OF = re.compile(
    r"\bupdate\s+of\s+(?P<cols>.*?)\bon\s+conv_network_deletions\b",
    re.IGNORECASE | re.DOTALL,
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
    adapters = adapter_subclasses(module, NetworkPort)
    if not adapters:
        out.append(f"{module.id}: no adapter implements NetworkPort")
    for cls in adapters:
        out.extend(f"{module.id}: {item}" for item in port_method_problems(cls, NetworkPort))
    if not has_deletion_handler(module):
        out.append(f"{module.id}: no on_network_deletion")
    sql = module_sql(module.path)
    if not _DELETION_TRIGGER.search(sql):
        out.append(f"{module.id}: no SQL trigger on conv_network_deletions")
    for cols in _UPDATE_OF.findall(sql):
        if not re.search(r"\bkind\b", cols, re.IGNORECASE):
            out.append(f"{module.id}: deletion trigger does not fire on kind")
            break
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
