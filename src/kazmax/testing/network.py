"""Check one public-network module against the contract."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from kazmax.kernel.diagnostics import note, with_module
from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.sql import module_sql
from kazmax.modules.conversations.ports import (
    EventEffect,
    NetworkCapabilities,
    NetworkPort,
)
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
_COPY_TYPE = re.compile(r"\b(?:text|varchar|jsonb?|bytea)\b", re.IGNORECASE)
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
        out.append(note("no_adapter_implements_networkport",
            f"{module.id}: no adapter implements NetworkPort"))
    for cls in adapters:
        out.extend(with_module(module.id, item) for item in port_method_problems(cls, NetworkPort))
        out.extend(_inbound_problems(module, installed, cls))
    sql = module_sql(module.path)
    if _COPY_TYPE.search(sql):
        if not has_deletion_handler(module):
            out.append(note("no_on_network_deletion", f"{module.id}: no on_network_deletion"))
        if not _DELETION_TRIGGER.search(sql):
            out.append(note("no_sql_trigger",
            f"{module.id}: no SQL trigger on conv_network_deletions"))
        for cols in _UPDATE_OF.findall(sql):
            if not re.search(r"\bkind\b", cols, re.IGNORECASE):
                out.append(note("does_not_fire_on_kind",
            f"{module.id}: deletion trigger does not fire on kind"))
                break
    declared, read_problems = declarations(module)
    out.extend(with_module(module.id, item) for item in read_problems)
    if not any(kind is RegistryKind.NETWORKS for kind, _item in declared):
        out.append(note("no_network_id", f"{module.id}: no network id"))
    if not any(kind is RegistryKind.FLOORS for kind, _item in declared):
        out.append(note("no_floors", f"{module.id}: no floors"))
    kinds = interaction_kinds(module)
    for kind in sorted(private_kind_inserts(module) - kinds):
        out.append(note("is_not_an_interaction_kind",
            f"{module.id}: private kind {kind} is not an interaction kind"))
    out.extend(_intake_problems(module))
    out.extend(_uuid_problems(module, installed))
    from kazmax.testing.binding import network_runtime_problems

    out.extend(network_runtime_problems(module, installed))
    return sorted(out)


_KIND = re.compile(r"[a-z0-9_]+(?:\.[a-z0-9_]+)+")


def _inbound_problems(
    module: ModuleInfo, installed: Sequence[ModuleInfo], cls: type,
) -> list[str]:
    """``EVENT_EFFECTS`` and ``UNBLOCKING_KINDS`` as the intake will read them.

    A report whose kind is an event is never stored as a message, so an event
    kind that is also an interaction kind would swallow messages.
    """
    shared = set()
    for other in installed:
        if other.id == "conversations":
            shared = interaction_kinds(other)
    messages = shared | interaction_kinds(module)
    out: list[str] = []
    effects = getattr(cls, "EVENT_EFFECTS", {})
    if not isinstance(effects, Mapping):
        out.append(note("event_effect", f"{module.id}: EVENT_EFFECTS is not a mapping"))
        effects = {}
    for kind, effect in effects.items():
        if not (
            isinstance(kind, str) and _KIND.fullmatch(kind) and kind not in messages
            and any(kind.startswith(prefix) for prefix in module.manifest.prefixes)
        ):
            out.append(note("event_effect",
                f"{module.id}: EVENT_EFFECTS kind {kind!r} is not a valid event kind"))
        elif not isinstance(effect, EventEffect):
            out.append(note("event_effect",
                f"{module.id}: EVENT_EFFECTS {kind} is not an EventEffect"))
    unblocking = getattr(cls, "UNBLOCKING_KINDS", frozenset())
    if isinstance(unblocking, str):
        out.append(note("unblocking_kind",
            f"{module.id}: UNBLOCKING_KINDS is one string, not a set of kinds"))
        unblocking = ()
    for kind in unblocking:
        if kind not in messages:
            out.append(note("unblocking_kind",
                f"{module.id}: UNBLOCKING_KINDS {kind!r} is not a declared interaction kind"))
    return out


_INTAKE = frozenset({"polling", "stream", "webhook"})
_INSERT = re.compile(
    r"insert\s+into\s+conv_private_kinds\b[^;]*;",
    re.IGNORECASE | re.DOTALL,
)
_UUID = re.compile(
    r"'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'",
    re.IGNORECASE,
)


def _intake_problems(module: ModuleInfo) -> list[str]:
    """A network module records intake as polling, stream, or webhook.

    ``capabilities().extras['intake']`` says the same word. The check calls
    capabilities even when the runtime would not.
    """
    if module.builtin:
        return []
    try:
        kinds = __import__(f"{module.package}.kinds", fromlist=["INTAKE"])
    except Exception:
        return [note("intake_must_be",
                 f"{module.id}: intake must be polling, stream, or webhook")]
    intake = getattr(kinds, "INTAKE", None)
    if intake not in _INTAKE:
        return [note("intake_must_be",
                 f"{module.id}: intake must be polling, stream, or webhook")]
    got = _capabilities_intake(module)
    if got != intake:
        return [note("does_not_match_intake",
                 f"{module.id}: capabilities intake does not match INTAKE")]
    return []


def _capabilities_intake(module: ModuleInfo) -> object:
    import asyncio

    adapters = adapter_subclasses(module, NetworkPort)
    if not adapters:
        return None
    try:
        inst = adapters[0]()
    except Exception:
        return None
    loop = asyncio.new_event_loop()
    try:
        result = inst.capabilities(None, None)
        if asyncio.iscoroutine(result) or asyncio.isfuture(result):
            result = loop.run_until_complete(result)
    except Exception:
        return None
    finally:
        loop.close()
    if not isinstance(result, NetworkCapabilities):
        return None
    return result.extras.get("intake")


def _private_uuids(module: ModuleInfo) -> set[str]:
    found: set[str] = set()
    for insert in _INSERT.finditer(module_sql(module.path)):
        found.update(item.lower() for item in _UUID.findall(insert.group(0)))
    return found


def _uuid_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """A private-kind uuid belongs to one module."""
    own = _private_uuids(module)
    out: list[str] = []
    for other in installed:
        if other.id == module.id:
            continue
        for item in sorted(own & _private_uuids(other)):
            out.append(note("private_kind_uuid",
            f"{module.id}: private kind uuid {item} is already used by {other.id}"))
    return out
