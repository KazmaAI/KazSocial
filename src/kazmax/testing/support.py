"""Checks shared by a network module and a channel module."""

from __future__ import annotations

import importlib
import inspect
import re
from collections.abc import Sequence

from kazmax.kernel.gates import (
    import_problems, module_files, permit_problems, record_problems, sdk_problems, table_problems,
)
from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.errors import ConfigError
from kazmax.kernel.registry import (
    RegistryKind, action_option_problems, build_registries, declarations, registry_problems,
)
from kazmax.kernel.sql import module_sql
from kazmax.options.anchors import legacy_tables
from kazmax.options.gates import adapter_registration_problems, stub_problems
from kazmax.testing.permits import _permit_for_check
from kazmax.kernel.base import Adapter

_PRIVATE = re.compile(
    r"insert\s+into\s+conv_private_kinds\b[^;]*;",
    re.IGNORECASE | re.DOTALL,
)
_QUOTED = re.compile(r"'([^']+)'")


def kind_overlap_problems(module: ModuleInfo) -> list[str]:
    """One id may sit in several registries. These overlaps are refused.

    A public action id is also an action kind. An interaction kind is not an
    action kind. The same id in two different registries is otherwise allowed,
    including a held id that is also an option or an action kind.

    A flow action a module declares must be declared public or private, once:
    the runtime lets a private interaction run a module's own action only when
    the module positively declares it private.
    """
    found, problems = declarations(module)
    if problems:
        return []
    ids: dict[RegistryKind, set[str]] = {}
    for kind, item in found:
        item_id = getattr(item, "id", None)
        if isinstance(item_id, str):
            ids.setdefault(kind, set()).add(item_id)
    public = ids.get(RegistryKind.PUBLIC_ACTIONS, set())
    private = ids.get(RegistryKind.PRIVATE_ACTIONS, set())
    actions = ids.get(RegistryKind.ACTION_KINDS, set())
    interactions = ids.get(RegistryKind.INTERACTION_KINDS, set())
    flow_actions = ids.get(RegistryKind.FLOW_ACTIONS, set())
    out: list[str] = []
    for item_id in sorted(public - actions):
        out.append(f"{module.id}: public action {item_id} is not an action kind")
    for item_id in sorted(private - actions):
        out.append(f"{module.id}: private action {item_id} is not an action kind")
    for item_id in sorted(public & private):
        out.append(f"{module.id}: action {item_id} is declared public and private")
    for item_id in sorted((flow_actions & actions) - public - private):
        out.append(f"{module.id}: flow action {item_id} is not declared public or private")
    for item_id in sorted(interactions & actions):
        out.append(f"{module.id}: interaction kind {item_id} is also an action kind")
    return out


def shared_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """Manifest, ids, prefixes, titles, tables, records, imports and NotWired."""
    out: list[str] = []
    man = module.manifest
    if not man.title.en or not man.title.ar or man.title.en == man.title.ar:
        out.append(f"{module.id}: the manifest needs an English title and a different Arabic title")
    if not man.prefixes:
        out.append(f"{module.id}: no id prefix")
    out.extend(item for item in registry_problems(installed, {}) if module.id in item)
    try:
        built = build_registries(tuple(installed))
    except ConfigError as exc:
        built = None
        out.extend(_acceptance_for(module.id, str(exc)))
    if built is not None:
        out.extend(
            item for item in action_option_problems(built)
            if _action_option_involves(item, module.id)
        )
    out.extend(kind_overlap_problems(module))
    out.extend(item for item in import_problems(installed) if item.startswith(module.package))
    out.extend(item for item in sdk_problems(installed) if item.startswith(module.package))
    out.extend(permit_problems({
        modname: (path.read_text(encoding="utf-8"), is_package)
        for modname, path, is_package in module_files(module, installed)
    }))
    out.extend(item for item in record_problems(installed) if item.startswith(f"{module.id}:"))
    out.extend(item for item in table_problems(installed, legacy_tables()) if item.startswith(f"{module.id}:")
               or item.startswith(tuple(f"{name}:" for name in _tables(module))))
    out.extend(_not_wired(module, installed))
    out.extend(_structure_problems(module, installed))
    from kazmax.kernel.gates import readiness_problems

    # Shapes are reported by port_method_problems. Startup passes them in.
    out.extend(readiness_problems(installed))
    return out


def _field_values(problem: str, name: str) -> list[str]:
    """The comma-separated ids after ``name=`` in one diagnostic."""
    marker = name + "="
    start = problem.find(marker)
    if start < 0:
        return []
    token = problem[start + len(marker):].split(" ", 1)[0]
    return [item for item in token.split(",") if item]


def _action_option_involves(problem: str, module_id: str) -> bool:
    """True when *module_id* owns the action or claims it."""
    return (
        problem.startswith(f"{module_id}:")
        or module_id in _field_values(problem, "owner")
        or module_id in _field_values(problem, "claimant")
    )


def _acceptance_for(module_id: str, message: str) -> list[str]:
    """Action-option lines from a refused registry build that name *module_id*."""
    prefix = "The modules' declarations have problems: "
    if message.startswith(prefix):
        message = message[len(prefix):]
    return [
        part for part in message.split("; ")
        if " owner=" in part and _action_option_involves(part, module_id)
    ]


def interaction_kinds(module: ModuleInfo) -> set[str]:
    """Interaction kind ids the module declares."""
    found, problems = declarations(module)
    if problems:
        return set()
    return {item.id for kind, item in found if kind is RegistryKind.INTERACTION_KINDS
            and hasattr(item, "id")}


def private_kind_inserts(module: ModuleInfo) -> set[str]:
    """Kind ids inserted into ``conv_private_kinds`` by this module."""
    found: set[str] = set()
    for match in _PRIVATE.finditer(module_sql(module.path)):
        found.update(item for item in _QUOTED.findall(match.group(0)) if "." in item)
    return found


def has_deletion_handler(module: ModuleInfo) -> bool:
    """Whether some Python file of the module defines ``on_network_deletion``."""
    for _name, path, _package in module_files(module, (module,)):
        if "def on_network_deletion" in path.read_text(encoding="utf-8"):
            return True
    return False


def adapter_subclasses(module: ModuleInfo, port: type) -> list[type]:
    """Adapter classes in the module that implement *port*."""
    return [cls for cls in _adapters(module) if issubclass(cls, port)]


def _tables(module: ModuleInfo) -> set[str]:
    from kazmax.kernel.sql import table_bodies

    return set(table_bodies(module_sql(module.path)))


def _adapters(module: ModuleInfo) -> list[type[Adapter]]:
    found: list[type[Adapter]] = []
    for path in sorted(module.path.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        relative = path.relative_to(module.path).with_suffix("")
        mod = importlib.import_module(module.package + "." + ".".join(relative.parts))
        for obj in vars(mod).values():
            if inspect.isclass(obj) and issubclass(obj, Adapter) and obj.__module__ == mod.__name__:
                found.append(obj)
    return found


def _option_index(installed: Sequence[ModuleInfo]) -> dict:
    """Options of the installed modules, including one found through an entry point.

    ``by_id`` knows the built-in modules only. A check of an outside module
    uses the modules it was given.
    """
    from kazmax.kernel.registry import RegistryKind, declarations
    from kazmax.options.model import Option
    from kazmax.options.registry import area_options

    opts = {opt.id: opt for opt in area_options()}
    for module in installed:
        items, problems = declarations(module)
        if problems:
            continue
        for kind, item in items:
            if kind is RegistryKind.OPTIONS and isinstance(item, Option):
                opts[item.id] = item
    return opts


def port_method_problems(cls: type, port: type) -> list[str]:
    """A missing port method, or one that does not accept the port's calls."""
    import inspect

    from kazmax.kernel.gates import same_call_shape

    out = []
    for name in sorted(getattr(port, "__abstractmethods__", ())):
        if name in getattr(cls, "__abstractmethods__", ()):
            out.append(f"{cls.__name__} missing port method {name}")
            continue
        impl = getattr(cls, name, None)
        original = getattr(port, name, None)
        if impl is None or original is None:
            continue
        if not inspect.iscoroutinefunction(impl):
            out.append(f"{cls.__name__}.{name} is not async")
            continue
        if not same_call_shape(impl, original):
            out.append(f"{cls.__name__}.{name} wrong port signature")
    return out


def collect_port_methods(modules: Sequence[ModuleInfo]) -> list[tuple[str, object, object]]:
    """Port methods a network or channel adapter implements, for the readiness check."""
    from kazmax.modules.channels.ports import ChannelPort
    from kazmax.modules.conversations.ports import NetworkPort

    pairs: list[tuple[str, object, object]] = []
    for module in modules:
        for port in (NetworkPort, ChannelPort):
            for cls in adapter_subclasses(module, port):
                for name in sorted(getattr(port, "__abstractmethods__", ())):
                    impl = getattr(cls, name, None)
                    original = getattr(port, name, None)
                    if impl is None or original is None:
                        continue
                    pairs.append((f"{cls.__name__}.{name}", impl, original))
    return pairs


def _own_options(module: ModuleInfo) -> list[object]:
    from kazmax.kernel.options import Option

    found, problems = declarations(module)
    if problems:
        return []
    return [
        item for kind, item in found
        if kind is RegistryKind.OPTIONS and isinstance(item, Option)
    ]


def _structure_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """Layer, kernel range, frozen fingerprint and option anchors."""
    from kazmax.kernel.decisions import DECIDED
    from kazmax.kernel.gates import contract_problems, dependency_problems
    from kazmax.options.anchors import problems as anchor_problems
    from kazmax.options.anchors import schema_tables
    from kazmax.options.registry import area_options

    out = [item for item in dependency_problems(installed) if item.startswith(module.id)]
    own = module.path / "decisions.md"
    text = own.read_text(encoding="utf-8") if own.is_file() else ""
    out.extend(contract_problems((module,), text, DECIDED))
    own = _own_options(module)
    if not own:
        return out
    by_id = {opt.id: opt for opt in area_options()}
    for other in installed:
        for opt in _own_options(other):
            by_id[opt.id] = opt  # type: ignore[attr-defined]
    own_ids = {opt.id for opt in own}  # type: ignore[attr-defined]
    found = anchor_problems(by_id.values(), tables=schema_tables(tuple(installed)))
    for item in found:
        if item.split(":", 1)[0] in own_ids:
            out.append(f"{module.id}: {item}")
    return out


def _not_wired(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    classes = _adapters(module)
    options = _option_index(installed)
    out = adapter_registration_problems(classes, options)
    out.extend(stub_problems(classes, options, _permit_for_check))
    return [f"{module.id}: {item}" for item in out]
