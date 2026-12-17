"""Check one staff-channel module against the contract.

A staff message is not an interaction, so the module has no network deletion
handler and inserts no private interaction kind.
"""

from __future__ import annotations

from collections.abc import Sequence

from kazmax.kernel.loader import ModuleInfo
from kazmax.modules.channels.ports import ChannelPort
from kazmax.modules.conversations.ports import NetworkPort
from kazmax.testing.support import (
    adapter_subclasses,
    has_deletion_handler,
    port_method_problems,
    private_kind_inserts,
    shared_problems,
)


def problems(module: ModuleInfo, installed: Sequence[ModuleInfo] | None = None) -> list[str]:
    """Problems in *module*. *installed* defaults to the built-in modules.

    The check covers the manifest, ids and prefixes, titles in both languages,
    the ChannelPort signatures, tables and row security, records, imports and
    NotWired behaviour. A deletion handler or a private kind is a problem:
    staff chat is not a public network.
    """
    from kazmax.kernel.loader import find_builtin

    installed = tuple(find_builtin() if installed is None else installed)
    out = shared_problems(module, installed)
    adapters = adapter_subclasses(module, ChannelPort)
    if not adapters:
        out.append(f"{module.id}: no adapter implements ChannelPort")
    for cls in adapters:
        out.extend(f"{module.id}: {item}" for item in port_method_problems(cls, ChannelPort))
    if adapter_subclasses(module, NetworkPort):
        out.append(f"{module.id}: a staff channel implements NetworkPort")
    if has_deletion_handler(module):
        out.append(f"{module.id}: a staff channel handles a network deletion")
    if private_kind_inserts(module):
        out.append(f"{module.id}: a staff channel registers a private interaction kind")
    return sorted(out)
