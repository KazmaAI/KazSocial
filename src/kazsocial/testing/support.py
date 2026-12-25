"""Checks shared by a network module and a channel module."""

from __future__ import annotations

import importlib
import inspect
import re
from collections.abc import Sequence

from kazsocial.kernel.diagnostics import note, with_module
from kazsocial.kernel.gates import (
    import_problems, module_files, permit_problems, record_problems, sdk_problems, table_problems,
)
from kazsocial.kernel.jobs import Job
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.registry import (
    RegistryKind, action_option_problems, build_registries, declarations, registry_problems,
)
from kazsocial.kernel.sql import module_sql
from kazsocial.options.anchors import legacy_tables
from kazsocial.options.gates import adapter_registration_problems, stub_problems
from kazsocial.testing.permits import _permit_for_check
from kazsocial.kernel.base import Adapter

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
        out.append(note("is_not_an_action_kind",
            f"{module.id}: public action {item_id} is not an action kind"))
    for item_id in sorted(private - actions):
        out.append(note("private_action",
            f"{module.id}: private action {item_id} is not an action kind"))
    for item_id in sorted(public & private):
        out.append(note("is_declared_public_and_private",
            f"{module.id}: action {item_id} is declared public and private"))
    for item_id in sorted((flow_actions & actions) - public - private):
        out.append(note("is_not_declared_public_or_private",
            f"{module.id}: flow action {item_id} is not declared public or private"))
    for item_id in sorted(interactions & actions):
        out.append(note("is_also_an_action_kind",
            f"{module.id}: interaction kind {item_id} is also an action kind"))
    return out


def job_problems(module: ModuleInfo) -> list[str]:
    """What is wrong with the periodic jobs of a module that is not built in."""
    if module.builtin:
        return []
    name = f"{module.package}.jobs"
    try:
        jobs = importlib.import_module(name).JOBS
    except ModuleNotFoundError as exc:
        if exc.name == name:
            return []
        jobs = exc
    except Exception as exc:  # noqa: BLE001 - reported to the developer
        jobs = exc
    if not isinstance(jobs, tuple):
        return [note("job_declaration", f"{module.id}: jobs.py has no tuple JOBS that imports")]
    mine = module.manifest.prefixes
    out = []
    for job in jobs:
        if not (
            isinstance(job, Job) and str(job.name).startswith(mine)
            and str(job.option_id).startswith(mine)
            and isinstance(job.every_s, int) and job.every_s >= 60
            and inspect.iscoroutinefunction(job.step)
        ):
            out.append(note("job_declaration",
                f"{module.id}: the job {getattr(job, 'name', job)!r} is not declared as it must be"))
    return out


def shared_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """Manifest, ids, prefixes, titles, tables, records, imports and NotWired."""
    out: list[str] = []
    man = module.manifest
    if not man.title.en or not man.title.ar or man.title.en == man.title.ar:
        out.append(note("different_arabic",
            f"{module.id}: the manifest needs an English title and a different Arabic title"))
    if not man.prefixes:
        out.append(note("no_id_prefix", f"{module.id}: no id prefix"))
    out.extend(item for item in registry_problems(installed, {}) if module.id in item)
    try:
        built = build_registries(tuple(installed))
    except ConfigError as exc:
        built = None
        out.extend(_acceptance_for(module.id, exc))
    if built is not None:
        out.extend(
            item for item in action_option_problems(built)
            if _action_option_involves(item, module.id)
        )
    from kazsocial.kernel.gates import (
        adapter_import_problems, crypto_problems, option_requires_problems,
    )

    out.extend(
        item for item in crypto_problems([module]) if module.package in item
    )
    out.extend(kind_overlap_problems(module))
    out.extend(item for item in import_problems(installed) if item.startswith(module.package))
    out.extend(
        item for item in option_requires_problems(installed) if item.startswith(module.package)
    )
    out.extend(
        item for item in adapter_import_problems(installed) if item.startswith(module.package)
    )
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
    out.extend(job_problems(module))
    from kazsocial.kernel.gates import readiness_problems

    # Shapes are reported by port_method_problems. Startup passes them in.
    # Another module's fault does not refuse this one: see others_faults.
    out.extend(item for item in readiness_problems(installed) if _names(item, module))
    # An SDK with two homes is found by both checks above: say it once.
    return list(dict.fromkeys(out))


def _names(problem: str, module: ModuleInfo) -> bool:
    """Whether a readiness problem names *module*, by its id or its package."""
    package = getattr(module, "package", module.id)
    names = (f"{module.id}:", f"{module.id}/", f"{package}:")
    return problem.startswith(names)


def others_faults(
    checked: Sequence[ModuleInfo], installed: Sequence[ModuleInfo],
) -> list[str]:
    """What startup refuses that names none of the *checked* modules."""
    from kazsocial.kernel.gates import readiness_problems

    return [
        item for item in readiness_problems(installed)
        if not any(_names(item, module) for module in checked)
    ]


def _field_list(problem: str, name: str) -> list[str]:
    """Ids passed on the diagnostic, not parsed out of its English."""
    fields = getattr(problem, "fields", None)
    if not isinstance(fields, dict):
        return []
    return [item for item in str(fields.get(name, "")).split(",") if item]


def _action_option_involves(problem: str, module_id: str) -> bool:
    """True when *module_id* owns the action or claims it."""
    return (
        problem.startswith(f"{module_id}:")
        or module_id in _field_list(problem, "owner")
        or module_id in _field_list(problem, "claimant")
    )


def _acceptance_for(module_id: str, exc: BaseException) -> list[str]:
    """Action-option problems from a refused registry build that name *module_id*."""
    found = getattr(exc, "problems", ())
    return [item for item in found if _action_option_involves(item, module_id)]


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
    from kazsocial.kernel.sql import table_bodies

    return set(table_bodies(module_sql(module.path)))


def _adapters(module: ModuleInfo) -> list[type[Adapter]]:
    from kazsocial.kernel.gates import module_adapters

    return module_adapters(module)


def _option_index(installed: Sequence[ModuleInfo]) -> dict:
    """Options of the installed modules, including one found through an entry point.

    ``by_id`` knows the built-in modules only. A check of an outside module
    uses the modules it was given.
    """
    from kazsocial.kernel.registry import RegistryKind, declarations
    from kazsocial.options.model import Option
    from kazsocial.options.registry import area_options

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

    from kazsocial.kernel.gates import same_call_shape

    out = []
    for name in sorted(getattr(port, "__abstractmethods__", ())):
        if name in getattr(cls, "__abstractmethods__", ()):
            out.append(note("missing_port_method", f"{cls.__name__} missing port method {name}"))
            continue
        impl = getattr(cls, name, None)
        original = getattr(port, name, None)
        if impl is None or original is None:
            continue
        if not inspect.iscoroutinefunction(impl):
            out.append(note("is_not_async", f"{cls.__name__}.{name} is not async"))
            continue
        if not same_call_shape(impl, original):
            out.append(note(
                "wrong_port_signature", f"{cls.__name__}.{name} wrong port signature",
            ))
    return out


def collect_port_methods(modules: Sequence[ModuleInfo]) -> list[tuple[str, object, object]]:
    """Port methods a network or channel adapter implements, for the readiness check."""
    from kazsocial.kernel.gates import collect_port_methods as collect
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.modules.conversations.ports import NetworkPort

    return collect(modules, (NetworkPort, ChannelPort))


def _own_options(module: ModuleInfo) -> list[object]:
    from kazsocial.kernel.options import Option

    found, problems = declarations(module)
    if problems:
        return []
    return [
        item for kind, item in found
        if kind is RegistryKind.OPTIONS and isinstance(item, Option)
    ]


def _structure_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """Layer, kernel range, frozen fingerprint and option anchors."""
    from kazsocial.kernel.decisions import DECIDED
    from kazsocial.kernel.gates import contract_problems, dependency_problems
    from kazsocial.options.anchors import problems as anchor_problems
    from kazsocial.options.anchors import schema_tables
    from kazsocial.options.registry import area_options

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
            out.append(with_module(module.id, item))
    return out


def _not_wired(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    classes = _adapters(module)
    options = _option_index(installed)
    out = adapter_registration_problems(classes, options)
    out.extend(stub_problems(classes, options, _permit_for_check))
    return [with_module(module.id, item) for item in out]
