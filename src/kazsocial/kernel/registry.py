"""Registries: the lists that modules fill, so a new module never edits a central file.

A module declares what it adds in its own files (docs/08-modules.md, "The
kernel"): options in ``options.py``, event types in ``events.py``, permissions
in ``permissions.py``, settings in ``settings.py``, API routes in ``api.py``,
pages in ``ui.py``, profiles in ``profiles.py``, and tools, flow triggers and
actions, action kinds, interaction kinds, networks, floors, held ids and metrics
in ``kinds.py``, and feature flags in ``flags.py``. Each is a tuple of objects with a text ``id`` and a
:class:`Bilingual` ``title``;
:class:`Declaration` is the plain one. Tables are read from the module's
migrations.

Every id starts with a prefix its module owns, and is declared once.
"""

from __future__ import annotations

from datetime import date, datetime

import importlib
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from kazsocial.kernel.diagnostics import Diagnostic, note
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo, find_modules
from kazsocial.kernel.sql import module_sql, table_bodies


class RegistryKind(StrEnum):
    OPTIONS = "options"
    EVENTS = "events"
    PERMISSIONS = "permissions"
    SETTINGS = "settings"
    ROUTES = "routes"
    PAGES = "pages"
    TOOLS = "tools"
    FLOW_TRIGGERS = "flow_triggers"
    FLOW_ACTIONS = "flow_actions"
    ACTION_KINDS = "action_kinds"
    INTERACTION_KINDS = "interaction_kinds"
    NETWORKS = "networks"
    FLOORS = "floors"
    HELD = "held"
    PUBLIC_ACTIONS = "public_actions"
    PRIVATE_ACTIONS = "private_actions"
    METRICS = "metrics"
    PROFILES = "profiles"
    FLAGS = "flags"
    CHANNEL_CAPABILITIES = "channel_capabilities"


#: Where a module declares each kind: (file in the module, without ``.py``; tuple in that file).
SOURCES: Final[dict[RegistryKind, tuple[str, str]]] = {
    RegistryKind.OPTIONS: ("options", "OPTIONS"),
    RegistryKind.EVENTS: ("events", "EVENTS"),
    RegistryKind.PERMISSIONS: ("permissions", "PERMISSIONS"),
    RegistryKind.SETTINGS: ("settings", "SETTINGS"),
    RegistryKind.ROUTES: ("api", "ROUTES"),
    RegistryKind.PAGES: ("ui", "PAGES"),
    RegistryKind.PROFILES: ("profiles", "PROFILES"),
    RegistryKind.FLAGS: ("flags", "FLAGS"),
    RegistryKind.TOOLS: ("kinds", "TOOLS"),
    RegistryKind.FLOW_TRIGGERS: ("kinds", "FLOW_TRIGGERS"),
    RegistryKind.FLOW_ACTIONS: ("kinds", "FLOW_ACTIONS"),
    RegistryKind.ACTION_KINDS: ("kinds", "ACTION_KINDS"),
    RegistryKind.INTERACTION_KINDS: ("kinds", "INTERACTION_KINDS"),
    RegistryKind.NETWORKS: ("kinds", "NETWORKS"),
    RegistryKind.FLOORS: ("kinds", "FLOORS"),
    RegistryKind.HELD: ("kinds", "HELD"),
    RegistryKind.PUBLIC_ACTIONS: ("kinds", "PUBLIC_ACTIONS"),
    RegistryKind.PRIVATE_ACTIONS: ("kinds", "PRIVATE_ACTIONS"),
    RegistryKind.METRICS: ("kinds", "METRICS"),
    RegistryKind.CHANNEL_CAPABILITIES: ("kinds", "CHANNEL_CAPABILITIES"),
}

REGISTERED_ID = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")


@dataclass(frozen=True, slots=True)
class Declaration:
    """A registered id and its title: an event type, a permission, a kind and so on."""

    id: str
    title: Bilingual
    notes: str = ""


@dataclass(frozen=True, slots=True)
class Registered:
    """One declaration, with the module that made it."""

    kind: RegistryKind
    id: str
    module: str
    value: object


@dataclass(frozen=True, slots=True)
class Registries:
    """Everything the modules declared."""

    entries: tuple[Registered, ...] = ()

    def ids(self, kind: RegistryKind) -> tuple[str, ...]:
        """The ids of *kind*, sorted."""
        return tuple(sorted(e.id for e in self.entries if e.kind is kind))

    def get(self, kind: RegistryKind, entry_id: str) -> Registered:
        """The declaration of *entry_id*; ``KeyError`` when there is none."""
        for entry in self.entries:
            if entry.kind is kind and entry.id == entry_id:
                return entry
        raise KeyError(f"{kind.value} id {entry_id!r}")


def unbound_action_sentences(
    option_ids: Sequence[str], modules: Sequence[ModuleInfo], registries: Registries,
) -> list[str]:
    """An outward network action the profile turns on, and no module binds.

    A governor approval is an option of a module that declares no network,
    anchored at ``ACTION_KINDS``. The registries must declare that action.
    A binding is not required. The option id's spelling is not read.
    """
    bound: set[str] = set()
    for module in modules:
        try:
            kinds = importlib.import_module(f"{module.package}.kinds")
        except ImportError:
            continue
        for item in getattr(kinds, "ACTION_METHODS", ()) or ():
            if isinstance(item, tuple) and item:
                bound.add(str(item[0]))
    networks = {
        entry.module for entry in registries.entries if entry.kind is RegistryKind.NETWORKS
    }
    offered = {
        entry.id for entry in registries.entries
        if entry.kind in (RegistryKind.PUBLIC_ACTIONS, RegistryKind.PRIVATE_ACTIONS)
    }
    declared = {
        entry.id for entry in registries.entries if entry.kind is RegistryKind.ACTION_KINDS
    }
    found: list[str] = []
    for option_id in option_ids:
        try:
            option = registries.get(RegistryKind.OPTIONS, option_id)
        except KeyError:
            continue
        action = str(getattr(option.value, "action", "") or "")
        if not action:
            continue
        anchor = str(getattr(option.value, "anchor", ""))
        if option.module not in networks and "ACTION_KINDS" in anchor:
            if action not in declared:
                found.append(f"An action has no binding: '{option_id}'.")
            continue
        outward = (
            action in offered or option_id in offered
            or (option.module in networks and (action in declared or option_id in declared))
        )
        if outward and action not in bound:
            found.append(f"An action has no binding: '{option_id}'.")
    return found


def _single_kind_files() -> frozenset[str]:
    counts: dict[str, int] = {}
    for file, _ in SOURCES.values():
        counts[file] = counts.get(file, 0) + 1
    return frozenset(f for f, n in counts.items() if n == 1)


def declarations(module: ModuleInfo) -> tuple[list[tuple[RegistryKind, object]], list[str]]:
    """What *module* declares, kind by kind, and the problems found while reading it."""
    found: list[tuple[RegistryKind, object]] = []
    problems: list[str] = []
    single = _single_kind_files()
    for kind, (file, name) in SOURCES.items():
        if not (module.path / f"{file}.py").is_file():
            continue
        try:
            source = importlib.import_module(f"{module.package}.{file}")
        except Exception as exc:  # the problem is reported, not hidden
            problems.append(f"{module.id}: {file}.py cannot be imported ({type(exc).__name__})")
            continue
        items = getattr(source, name, None)
        if items is None and file not in single:
            continue
        if not isinstance(items, tuple):
            if f"{module.id}: {file}.py has no tuple {name}" not in problems:
                problems.append(f"{module.id}: {file}.py has no tuple {name}")
            continue
        found.extend((kind, item) for item in items)
    return found, problems


def _prefix_overlaps(modules: Sequence[ModuleInfo]) -> list[str]:
    owned = sorted((p, m.id) for m in modules for p in m.manifest.prefixes)
    out = []
    for i, (pa, ma) in enumerate(owned):
        for pb, mb in owned[i + 1:]:
            if ma != mb and (pa.startswith(pb) or pb.startswith(pa)):
                first, second = sorted([(ma, pa), (mb, pb)])
                out.append(f"prefixes overlap: {first[1]} ({first[0]}) and {second[1]} ({second[0]})")
    return sorted(set(out))


_TERMS_DAY = re.compile(r"(?<!\d)(?:[1-9]|[12]\d|3[01])(?!\d)")
_TERMS_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
#: A whole ISO date, and a zero-padded day written before its month's name. The
#: month of "2026-08" is neither.
_TERMS_ISO = re.compile(r"(?<![\d-])(?:19|20)\d{2}-\d{2}-\d{2}(?![\d-])")
_TERMS_PADDED = re.compile(r"(?<![\d./-])0[1-9](?=\s+[^\W\d_])")


def _dated(text: str) -> bool:
    """Whether *text* writes a day and a year."""
    for found in _TERMS_ISO.findall(text):
        try:
            date.fromisoformat(found)
        except ValueError:
            continue
        return True
    day = _TERMS_DAY.search(text) or _TERMS_PADDED.search(text)
    return day is not None and _TERMS_YEAR.search(text) is not None


def terms_read_value(raw: object) -> str | None:
    """A notice's ``terms_read``: "" not said, "no", or the day. None is invalid."""
    if raw is None:
        return ""
    if raw is False:
        return "no"
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw.isoformat()
    if not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        return None


def terms_were_read(notices: Sequence[object], *, network: bool) -> bool:
    """Whether a module with a wired outward action may be called ready.

    No notice may say the terms were not read. A network, and any profile that
    cites an https page, needs a notice that records the day of a reading.
    """
    from urllib.parse import urlparse

    said = [str(getattr(item, "terms_read", "") or "") for item in notices]
    if "no" in said:
        return False
    cites = any(
        urlparse(str(getattr(item, "source", "") or "")).scheme == "https" for item in notices)
    return any(said) or not (network or cites)


def terms_notice_ready(notices: Sequence[object]) -> bool:
    """A network's terms notice has both languages, an https page, and a date.

    The check cannot prove the page is the platform's own. A person confirms that.
    """
    from urllib.parse import urlparse

    for notice in notices:
        text = getattr(notice, "text", None)
        source = str(getattr(notice, "source", "") or "").strip()
        en = str(getattr(text, "en", "") or "")
        ar = str(getattr(text, "ar", "") or "")
        page = urlparse(source)
        dated = _dated(en) and _dated(ar)
        if en and ar and en != ar and dated and page.scheme == "https" and page.hostname:
            return True
    return False


def unwired_option_notices(
    option_ids: Sequence[str], registries: Registries,
) -> list[Diagnostic]:
    """Options the profile turns on that do not run yet.

    A notice, not a refusal. The option id is in both languages. The code is
    ``option_not_wired``.
    """
    from kazsocial.kernel.options import Status

    found: list[Diagnostic] = []
    for option_id in option_ids:
        try:
            option = registries.get(RegistryKind.OPTIONS, option_id)
        except KeyError:
            continue
        status = getattr(option.value, "status", Status.STUB)
        if status is Status.WIRED or str(status) == Status.WIRED.value:
            continue
        en = f"'{option_id}' is not wired yet. Turning it on does not put it in force."
        ar = f"'{option_id}' غير موصول بعد. تشغيله لا يجعله نافذا."
        found.append(Diagnostic(
            en, "option_not_wired", ar,
            "Leave it on only when the profile means to. Do not treat it as running.",
            "اتركه مضاء فقط إن قصده الملف. لا تعامله على أنه يعمل.",
            {"option_id": option_id},
        ))
    return found


def registry_problems(modules: Sequence[ModuleInfo],
                      legacy_ids: Mapping[RegistryKind, frozenset[str]]) -> list[str]:
    """Problems with what *modules* declare; *legacy_ids* are ids declared outside the modules."""
    out = _prefix_overlaps(modules)
    owners: dict[tuple[RegistryKind, str], list[str]] = {}
    for module in sorted(modules, key=lambda m: m.id):
        items, problems = declarations(module)
        out.extend(problems)
        prefixes = module.manifest.prefixes
        for index, (kind, item) in enumerate(items):
            item_id, title = getattr(item, "id", None), getattr(item, "title", None)
            if not isinstance(item_id, str) or not isinstance(title, Bilingual):
                position = sum(1 for k, _ in items[:index] if k is kind)
                out.append(f"{module.id}: {kind.value} entry {position} "
                           "has no text id and English and Arabic title")
                continue
            if not REGISTERED_ID.fullmatch(item_id):
                out.append(f"{module.id}: {kind.value} id '{item_id}' is not dotted lowercase")
                continue
            if not any(item_id.startswith(p) for p in prefixes):
                out.append(f"{module.id}: {kind.value} id '{item_id}' is not under its prefixes "
                           + ", ".join(prefixes))
            if item_id in legacy_ids.get(kind, frozenset()):
                out.append(f"{module.id}: {kind.value} id '{item_id}' "
                           "is already declared outside the modules")
            owners.setdefault((kind, item_id), []).append(module.id)
    for (kind, item_id), mods in sorted(owners.items()):
        if len(mods) > 1:
            out.append(f"{kind.value} id '{item_id}' is declared by " + " and ".join(mods))
    return out


def action_option_problems(registries: object) -> list[str]:
    """Each action kind has one option, and that option's module owns the kind.

    A missing option, a second option, an option in another module, or an
    option that names an id that is not an action kind is a problem. Notes
    are not read.
    """
    if not isinstance(registries, Registries):
        return ["action options: the registries are not built"]
    kinds: dict[str, str] = {}
    claims: dict[str, list[tuple[str, str]]] = {}
    for entry in registries.entries:
        if entry.kind is RegistryKind.ACTION_KINDS:
            kinds[entry.id] = entry.module
        elif entry.kind is RegistryKind.OPTIONS:
            declared = getattr(entry.value, "action", "") or ""
            if declared:
                claims.setdefault(declared, []).append((entry.id, entry.module))
    out: list[str] = []
    for action, owner in sorted(kinds.items()):
        found = claims.get(action, [])
        if not found:
            out.append(f"{owner}: action kind {action} has no option")
        elif len(found) > 1 or found[0][1] != owner:
            claimants = ",".join(sorted({item[1] for item in found}))
            names = ",".join(sorted(item[0] for item in found))
            out.append(note(
                "action_claimed",
                f"{owner}: action kind {action} owner={owner} "
                f"claimant={claimants} options={names}",
                owner=owner,
                claimant=claimants,
                options=names,
            ))
    for action, found in sorted(claims.items()):
        if action not in kinds:
            for option_id, module_id in found:
                out.append(
                    f"{module_id}: option {option_id} names action {action}, which is not a kind"
                )
    return out


def action_visibility_problems(registries: Registries) -> list[str]:
    """Every executable action has exactly one visibility classification.

    An action in both lists has two answers. A flow action that is also an
    action kind has none when it is in neither. The send path resolves this
    once, and it refuses an action with no single answer.
    """
    public = {e.id for e in registries.entries if e.kind is RegistryKind.PUBLIC_ACTIONS}
    private = {e.id for e in registries.entries if e.kind is RegistryKind.PRIVATE_ACTIONS}
    actions = {e.id for e in registries.entries if e.kind is RegistryKind.ACTION_KINDS}
    flow_actions = {e.id for e in registries.entries if e.kind is RegistryKind.FLOW_ACTIONS}
    out = [
        f"action {action} is declared public and private"
        for action in sorted(public & private)
    ]
    out.extend(
        f"flow action {action} has no visibility declaration"
        for action in sorted((actions & flow_actions) - public - private)
    )
    return out


def build_registries(modules: Sequence[ModuleInfo],
                     legacy_ids: Mapping[RegistryKind, frozenset[str]] | None = None) -> Registries:
    """Every declaration of *modules*; ``ConfigError`` when any of them has a problem."""
    problems = registry_problems(modules, legacy_ids or {})
    if problems:
        raise ConfigError(
            "The modules' declarations have problems: " + "; ".join(problems),
            tuple(problems),
        )
    entries = []
    for module in modules:
        items, _ = declarations(module)
        entries.extend(Registered(kind, item.id, module.id, item)  # type: ignore[attr-defined]
                       for kind, item in items)
    built = Registries(tuple(entries))
    acceptance = action_visibility_problems(built) + action_option_problems(built)
    if acceptance:
        raise ConfigError(
            "The modules' declarations have problems: " + "; ".join(acceptance),
            tuple(acceptance),
        )
    return built


def registries_at_start(
    modules: Sequence[ModuleInfo] | None = None,
    enabled: Collection[str] | None = None,
) -> Registries:
    """The registries of the modules that are installed and enabled.

    Built at start and passed into :func:`require`. There is no process-wide
    cache. *modules* defaults to :func:`~kazsocial.kernel.loader.find_modules`:
    the built-in folders and the ``kazsocial.modules`` entry-point group. Until
    profiles exist, every installed module is enabled.
    """
    installed = find_modules() if modules is None else tuple(modules)
    if enabled is None:
        chosen = installed
    else:
        chosen = tuple(module for module in installed if module.id in enabled)
    return build_registries(chosen)


def require(
    registries: object, kind: RegistryKind, entry_id: str, *, message: str, reason: str,
) -> None:
    """Refuse *entry_id* unless *registries* registers it as *kind*.

    *registries* is what :func:`registries_at_start` built and the caller
    passed in. The tables store the id as text. They do not copy the list,
    so a new module adds an id without a migration.
    """
    from kazsocial.kernel.errors import RefusedBeforeEffect

    if not isinstance(registries, Registries):
        raise ConfigError("Build the registries at start and pass them in.")
    if entry_id not in set(registries.ids(kind)):
        raise RefusedBeforeEffect(message, reason=reason)


def table_owners(modules: Sequence[ModuleInfo]) -> dict[str, str]:
    """Table name -> the id of the module whose migrations create it."""
    out: dict[str, str] = {}
    for module in modules:
        for table in table_bodies(module_sql(module.path)):
            out.setdefault(table, module.id)
    return out
