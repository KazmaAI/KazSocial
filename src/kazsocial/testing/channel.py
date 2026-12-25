"""Check one staff-channel module against the contract.

A staff message is not an interaction, so the module has no network deletion
handler and inserts no private interaction kind.
"""

from __future__ import annotations

from collections.abc import Sequence

import inspect

from kazsocial.kernel.diagnostics import note, with_module
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.registry import RegistryKind, declarations
from kazsocial.modules.channels.ports import ChannelPort
from kazsocial.modules.conversations.ports import NetworkPort
from kazsocial.testing.support import (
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
    from kazsocial.kernel.loader import find_builtin

    installed = tuple(find_builtin() if installed is None else installed)
    out = shared_problems(module, installed)
    adapters = adapter_subclasses(module, ChannelPort)
    if not adapters:
        out.append(note("no_adapter_implements_channelport",
            f"{module.id}: no adapter implements ChannelPort"))
    for cls in adapters:
        out.extend(with_module(module.id, item) for item in port_method_problems(cls, ChannelPort))
        if cls.open_stream is not ChannelPort.open_stream:
            from kazsocial.modules.channels.ports import IncomingMessage
            from kazsocial.options.gates import _fixtures_of
            from kazsocial.testing.streams import stream_problems

            out.extend(stream_problems(
                module.id, cls, IncomingMessage, _fixtures_of(module.package), channel=True))
    if adapter_subclasses(module, NetworkPort):
        out.append(note("implements_networkport",
            f"{module.id}: a staff channel implements NetworkPort"))
    if has_deletion_handler(module):
        out.append(note("handles_a_network_deletion",
            f"{module.id}: a staff channel handles a network deletion"))
    if private_kind_inserts(module):
        out.append(note("private_interaction_kind",
            f"{module.id}: a staff channel registers a private interaction kind"))
    out.extend(_registry_problems(module))
    out.extend(_simulator_problems(module))
    from kazsocial.testing.binding import channel_runtime_problems

    out.extend(channel_runtime_problems(module, installed))
    return sorted(out)


def _registry_problems(module: ModuleInfo) -> list[str]:
    """A staff channel declares no network id, interaction kind or floor."""
    found, _problems = declarations(module)
    seen: set[RegistryKind] = set()
    out: list[str] = []
    labels = {
        RegistryKind.NETWORKS: ("declares_a_network_id", "a staff channel declares a network id"),
        RegistryKind.INTERACTION_KINDS: (
            "declares_an_interaction_kind", "a staff channel declares an interaction kind",
        ),
        RegistryKind.FLOORS: ("declares_a_floor", "a staff channel declares a floor"),
    }
    for kind, _item in found:
        if kind in labels and kind not in seen:
            seen.add(kind)
            code, label = labels[kind]
            out.append(note(code, f"{module.id}: {label}"))
    return out


def _simulators(module: ModuleInfo) -> list[type]:
    """In-memory staff simulators: a card, a code, and a redeem."""
    import importlib

    found: list[type] = []
    for path in sorted(module.path.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        relative = path.relative_to(module.path).with_suffix("")
        mod = importlib.import_module(module.package + "." + ".".join(relative.parts))
        for obj in vars(mod).values():
            if not inspect.isclass(obj) or obj.__module__ != mod.__name__:
                continue
            issue = getattr(obj, "issue_code", None)
            redeem = getattr(obj, "redeem", None)
            send = getattr(obj, "send_card", None)
            if issue is None or redeem is None or send is None:
                continue
            if inspect.iscoroutinefunction(issue):
                continue
            found.append(obj)
    return found


def _simulator_problems(module: ModuleInfo) -> list[str]:
    """The guide's staff rules: a bound card, and a code that is not reused.

    A staff module with no simulator has not shown those rules. Discovery of
    nothing is not a pass.
    """
    found = _simulators(module)
    if not found:
        # The product channels module is the desk. A copied staff module ships a simulator.
        if module.builtin:
            return []
        return [note("no_staff_simulator", f"{module.id}: no staff simulator")]
    out: list[str] = []
    for cls in found:
        try:
            sim = cls()
        except Exception as exc:  # noqa: BLE001 - reported
            out.append(f"{module.id}: the staff simulator does not build ({type(exc).__name__})")
            continue
        params = inspect.signature(cls.send_card).parameters
        if "draft_id" not in params or "version" not in params:
            out.append(note("not_bound_to_a_draft",
            f"{module.id}: a card is not bound to a draft version"))
        else:
            try:
                sim.send_card("approve", "", "")
            except (TypeError, ValueError):
                pass
            else:
                out.append(note("blank_version", f"{module.id}: a card accepted a blank version"))
        try:
            first = sim.issue_code("member-1")
        except Exception as exc:  # noqa: BLE001 - reported
            out.append(f"{module.id}: a staff code could not be issued ({type(exc).__name__})")
            continue
        if first == "one-time":
            out.append(note("literal_code",
            f"{module.id}: a staff channel uses the literal code one-time"))
        second: str | None
        try:
            second = sim.issue_code("member-2")
        except ValueError:
            second = None
        else:
            if second == first:
                out.append(note("reuses_one_code",
            f"{module.id}: a staff channel reuses one code for two members"))
        try:
            member = sim.redeem(first)
        except Exception:  # noqa: BLE001 - reported below
            out.append(f"{module.id}: a staff code could not be redeemed")
            continue
        if member != "member-1":
            out.append(note("reuses_one_code",
            f"{module.id}: a staff channel reuses one code for two members"))
        try:
            sim.redeem(first)
        except Exception:  # noqa: BLE001 - the second redeem must fail
            pass
        else:
            out.append(note("redeemed_twice", f"{module.id}: a one-time code was redeemed twice"))
        if isinstance(second, str) and second != first:
            try:
                other = sim.redeem(second)
            except Exception:  # noqa: BLE001 - reported
                other = ""
            if other != "member-2":
                out.append(note("reuses_one_code",
            f"{module.id}: a staff channel reuses one code for two members"))
    return out
