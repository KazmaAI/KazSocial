"""Load one module's profiles and refuse one the built-in validator would refuse.

``PROFILES`` is the tuple in ``profiles.py``. Each item is a
:class:`~kazsocial.kernel.registry.Declaration`: an id and a title in English
and Arabic. The data file is ``profiles/<id>.toml``.
"""

from __future__ import annotations

import importlib
import re
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path

from kazsocial.kernel.diagnostics import Diagnostic, note, with_module
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.registry import (
    terms_read_value, terms_were_read, _dated,
    RegistryKind,
    Registries,
    build_registries,
    declarations,
)
from kazsocial.modules.conversations.ports import action_visibility
from kazsocial.modules.profiles.ports import Notice, Profile

_SAFE = re.compile(r"[A-Za-z0-9_.]+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_VALUE_TYPES = frozenset({"token", "email", "integer", "boolean"})
_GOVERNOR_SETTINGS = ("governor.circuit.default", "governor.public_approval")
#: ACTION_METHODS roles that answer the person who wrote.
_ANSWERING_ROLES = frozenset({"in_reply_to", "person", "conversation"})
#: Circuit modes that refuse such a person while no circuit row names them.
_ADMITS_NO_AUTHOR = frozenset({"allowlist", "closed"})

_KEYS = frozenset({
    "id", "version", "extends", "title_en", "title_ar",
    "modules", "options_on", "options_off", "settings", "notices", "inputs",
})


def _strings(value: object) -> tuple[str, ...] | str:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return "must be a list of text"
    return tuple(value)


def read_profile(path: Path) -> Profile | str:
    """One profile file, or an English reason it cannot be read."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        return note("profile_shape", f"Profile file '{path.name}' is not valid TOML.")
    if not isinstance(data, dict):
        return note("profile_shape", "A profile file must be a table.")
    unknown = sorted(set(data) - _KEYS)
    if unknown:
        return note("profile_shape", f"Unknown profile key '{unknown[0]}'.")
    for key in ("id", "title_en", "title_ar"):
        if not isinstance(data.get(key), str) or not str(data.get(key)).strip():
            return note("profile_shape", f"Profile key '{key}' is missing.")
    version = data.get("version", "")
    if isinstance(version, bool) or not isinstance(version, (str, int)):
        return note("profile_shape", "Profile version must be text.")
    try:
        title = Bilingual(str(data["title_en"]), str(data["title_ar"]))
    except ValueError:
        return note("profile_shape", "The profile title needs English and Arabic.")
    notices: list[Notice] = []
    for item in data.get("notices", []):
        if not isinstance(item, dict):
            return note("profile_shape", "A notice must be a table.")
        try:
            text = Bilingual(str(item.get("en", "")), str(item.get("ar", "")))
        except ValueError:
            return note("profile_shape", "A notice needs English and Arabic.")
        source = item.get("source", "")
        if not isinstance(source, str):
            return note("profile_shape", "A notice source must be text.")
        read = terms_read_value(item.get("terms_read"))
        if read is None:
            return note("profile_shape", "A notice's terms_read is a date (YYYY-MM-DD) or false.")
        notices.append(Notice(text, source, terms_read=read))
    settings_raw = data.get("settings", {})
    if not isinstance(settings_raw, dict):
        return note("profile_shape", "Profile settings must be a table.")
    extends = data.get("extends", "")
    if not isinstance(extends, str):
        return note("profile_shape", "Profile extends must be text.")
    modules = _strings(data.get("modules", []))
    options_on = _strings(data.get("options_on", []))
    options_off = _strings(data.get("options_off", []))
    inputs = _strings(data.get("inputs", []))
    for key, value in (
        ("modules", modules), ("options_on", options_on),
        ("options_off", options_off), ("inputs", inputs),
    ):
        if isinstance(value, str):
            return note("profile_shape", f"Profile key '{key}' {value}.")
    return Profile(
        str(data["id"]), title, str(version), extends,
        modules, options_on, options_off,
        tuple(settings_raw.items()), tuple(notices), inputs,
    )


def _table_sentences(option_ids: Sequence[str], registries: Registries) -> list[str]:
    tables = {
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.OPTIONS
        and str(getattr(entry.value, "anchor", "")).startswith("table:")
    }
    return [
        note("table_choice", f"A table is not a choice: '{option_id}'.")
        for option_id in option_ids if option_id in tables
    ]


def _network_option_sentences(
    present: set[str], option_ids: Sequence[str], registries: Registries,
) -> list[str]:
    on = set(option_ids)
    found = []
    for entry in registries.entries:
        if entry.kind is not RegistryKind.NETWORKS or entry.module not in present:
            continue
        if entry.id in on:
            continue
        found.append(note("network_option",
            f"A profile that uses a network must turn '{entry.id}' on."))
    return found


def _unbound_sentences(
    option_ids: Sequence[str], modules: Sequence[ModuleInfo], registries: Registries,
) -> list[str]:
    from kazsocial.kernel.registry import unbound_action_sentences

    return unbound_action_sentences(option_ids, modules, registries)


def _lacking(notice: object) -> tuple[list[str], list[str]]:
    """What one notice has not got to be a terms record, in English and Arabic."""
    from urllib.parse import urlparse

    text = getattr(notice, "text", None)
    en, ar = str(getattr(text, "en", "") or ""), str(getattr(text, "ar", "") or "")
    page = urlparse(str(getattr(notice, "source", "") or "").strip())
    found = []
    if not _dated(en):
        found.append(("a date in the English text", "تاريخ في النص الإنجليزي"))
    if not _dated(ar):
        found.append(("a date in the Arabic text", "تاريخ في النص العربي"))
    if en == ar:
        found.append(("an Arabic text that differs from the English", "نص عربي غير الإنجليزي"))
    if page.scheme != "https" or not page.hostname:
        found.append(("an https page in source", "صفحة https في source"))
    return [item[0] for item in found], [item[1] for item in found]


def _terms_sentences(
    profile_id: str, notices: Sequence[object], present: set[str], registries: Registries,
) -> list[str]:
    uses = any(
        entry.kind is RegistryKind.NETWORKS and entry.module in present
        for entry in registries.entries
    )
    if not uses:
        return []
    from kazsocial.kernel.registry import terms_notice_ready

    if terms_notice_ready(notices):
        return []
    said, said_ar = [], []
    for number, notice in enumerate(notices, start=1):
        en, ar = _lacking(notice)
        if not getattr(notice, "terms_read", None):
            en.append("a terms_read day (needed once an action is wired)")
            ar.append("يوم terms_read (يلزم حين يوصل إجراء)")
        said.append(f"notice {number} lacks: {', '.join(en)}")
        said_ar.append(f"الإشعار {number} ينقصه: {'، '.join(ar)}")
    missing = "; ".join(said) or "it has no notice"
    # The problem line is the built-in validator's own; what is missing goes
    # with what to do.
    return [note(
        "platform_terms",
        "A profile that turns a network on must record the platform terms.",
        missing=f"Profile '{profile_id}': {missing}.",
        missing_ar=f"الملف '{profile_id}': {'؛ '.join(said_ar) or 'لا إشعار فيه'}.",
    )]


def _verdict(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
) -> tuple[list[str], list[str]]:
    """The refusal sentences, and the options the profile turns on."""
    chain, broken = _chain(profile, profiles)
    if broken:
        return [broken], []
    for item in chain:
        if not _SAFE.fullmatch(item.version or ""):
            return [note("no_version", f"Profile '{item.id}' has no usable version.")], []
    named, options, settings, inputs = _merged(chain)
    by_id = {module.id: module for module in modules}
    enabled, missing = _closure(named, by_id)
    floors = {entry.id for entry in registries.entries if entry.kind is RegistryKind.FLOORS}
    held: dict[str, Bilingual] = {}
    for entry in registries.entries:
        title = getattr(entry.value, "title", None)
        if entry.kind is RegistryKind.HELD and isinstance(title, Bilingual):
            held[entry.id] = title
    option_ids = set(registries.ids(RegistryKind.OPTIONS))
    setting_ids = set(registries.ids(RegistryKind.SETTINGS))
    found = list(missing)
    on = sorted(option_id for option_id, flag in options.items() if flag)
    off = sorted(option_id for option_id, flag in options.items() if not flag)
    for option_id in on:
        if option_id in held:
            reason = held[option_id]
            found.append(note(
                "stays_off",
                f"'{option_id}' stays off until the network answers. {reason.en}"))
        elif _outside_model(registries, option_id):
            found.append(note("outside_model",
            f"An outside model is not on by default: '{option_id}'."))
        elif option_id not in option_ids and option_id not in floors:
            found.append(note("unknown_id", f"Unknown id '{option_id}'."))
    for option_id in off:
        if option_id in floors:
            found.append(note("is_not_a_choice", f"A floor is not a choice: '{option_id}'."))
        elif option_id not in option_ids:
            found.append(note("unknown_id", f"Unknown id '{option_id}'."))
    present = {module_id for module_id in enabled if module_id in by_id}
    for option_id in on:
        if option_id in held or _outside_model(registries, option_id):
            continue
        owner = _owner(registries, option_id)
        if owner is not None and owner not in present:
            found.append(note("needs_module", f"Option '{option_id}' needs module '{owner}'."))
    for key, value in settings.items():
        if key not in setting_ids:
            found.append(note("unknown_id", f"Unknown id '{key}'."))
            continue
        owner = _owner(registries, key)
        if owner is not None and owner not in present:
            found.append(note("needs_module", f"Option '{key}' needs module '{owner}'."))
            continue
        reason = _setting_reason(registries, key, value)
        if reason:
            found.append(reason)
    for key in inputs:
        if key not in setting_ids:
            found.append(note("unknown_id", f"Unknown id '{key}'."))
            continue
        owner = _owner(registries, key)
        if owner is not None and owner not in present:
            found.append(note("needs_module", f"Option '{key}' needs module '{owner}'."))
    notices = [notice for item in chain for notice in item.notices]
    found.extend(_network_governor(named, on, settings))
    found.extend(_table_sentences([*on, *off], registries))
    found.extend(_network_action(named, on, registries))
    found.extend(_network_option_sentences(present, on, registries))
    found.extend(_unbound_sentences(on, tuple(modules), registries))
    found.extend(_terms_sentences(profile.id, notices, present, registries))
    if not named and not on:
        found.append(note("turns_nothing_on", "A profile that turns nothing on is refused."))
    return found, on


def off_bound_actions(
    module: object,
    profile: Profile,
    profiles: Mapping[str, Profile],
    registries: Registries,
) -> list[Diagnostic]:
    """A bound action whose option this profile leaves off, named in both languages.

    The English, the Arabic and both remedies name the action and the option.
    """
    from kazsocial.modules.profiles.ports import option_for_action

    chain, broken = _chain(profile, profiles)
    if broken:
        return []
    _named, options, _settings, _inputs = _merged(chain)
    on = {option_id for option_id, flag in options.items() if flag}
    package = getattr(module, "package", "")
    try:
        kinds = importlib.import_module(f"{package}.kinds")
    except ImportError:
        return []
    found: list[Diagnostic] = []
    seen: set[str] = set()
    for item in getattr(kinds, "ACTION_METHODS", ()) or ():
        if not (isinstance(item, tuple) and item):
            continue
        action = str(item[0])
        if action in seen:
            continue
        seen.add(action)
        option_id = option_for_action(registries, action)
        if not isinstance(option_id, str) or option_id in on:
            continue
        en = (
            f"Profile '{profile.id}' leaves action '{action}' off. "
            f"Turn option '{option_id}' on."
        )
        ar = (
            f"الملف '{profile.id}' يترك الإجراء '{action}' متوقفا. "
            f"شغّل الخيار '{option_id}'."
        )
        do_en = (
            f"Add '{option_id}' to options_on. It is the option for action '{action}'."
        )
        do_ar = (
            f"أضف '{option_id}' إلى options_on. هو خيار الإجراء '{action}'."
        )
        found.append(Diagnostic(
            en, "bound_action_off", ar, do_en, do_ar,
            {"action": action, "option": option_id},
        ))
    return found


def examine_profile(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
) -> list[str]:
    """English reasons *profile* is refused. Empty when it can be applied.

    The sentences match the built-in validator. A test fails when they drift.
    """
    found, _on = _verdict(profile, profiles, modules, registries)
    return found


def profile_notices(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
) -> list[object]:
    """Stubs the profile turns on. Empty when the profile is refused."""
    from kazsocial.kernel.registry import unwired_option_notices

    found, on = _verdict(profile, profiles, modules, registries)
    if found:
        return []
    return list(unwired_option_notices(on, registries))


def _declared_type(registries: Registries, key: str) -> str:
    try:
        entry = registries.get(RegistryKind.SETTINGS, key)
    except KeyError:
        return "token"
    named = getattr(entry.value, "value_type", "") or ""
    if named:
        return named if named in _VALUE_TYPES else ""
    minimum = getattr(entry.value, "minimum", None)
    maximum = getattr(entry.value, "maximum", None)
    if isinstance(minimum, int) or isinstance(maximum, int):
        return "integer"
    return "token"


def _beyond(registries: Registries, key: str, value: object) -> bool:
    try:
        entry = registries.get(RegistryKind.SETTINGS, key)
    except KeyError:
        return False
    maximum = getattr(entry.value, "maximum", None)
    minimum = getattr(entry.value, "minimum", None)
    if maximum is None and minimum is None:
        return False
    if isinstance(value, bool) or not isinstance(value, int):
        return True
    if maximum is not None and value > maximum:
        return True
    return minimum is not None and value < minimum


def _setting_reason(registries: Registries, key: str, value: object) -> str:
    """The English sentence the built-in validator uses. Empty when the value fits."""
    if _beyond(registries, key, value):
        return note("beyond_its_floor", f"The setting '{key}' is beyond its floor.")
    kind = _declared_type(registries, key)
    if kind == "boolean":
        ok = isinstance(value, bool)
    elif kind == "integer":
        ok = not isinstance(value, bool) and isinstance(value, int)
    elif kind == "email":
        ok = isinstance(value, str) and _EMAIL.fullmatch(value) is not None
    elif kind == "token":
        ok = isinstance(value, str) and _SAFE.fullmatch(value) is not None
        if ok:
            try:
                entry = registries.get(RegistryKind.SETTINGS, key)
            except KeyError:
                entry = None
            choices = tuple(getattr(entry.value, "choices", ()) or ()) if entry is not None else ()
            if choices and value not in choices:
                return note("not_one_of", f"The setting '{key}' must be one of: {', '.join(choices)}.")
    else:
        ok = False
    if ok:
        return ""
    if kind == "email":
        return note("not_email", f"The setting '{key}' is not a valid email.")
    if kind == "token":
        return note("not_token", f"The setting '{key}' is not a token of its declared type.")
    return note("setting_type", f"The setting '{key}' does not match its declared type.")


def _is_action(registries: Registries, option_id: str) -> bool:
    """Whether *option_id* is an action the runtime can dispatch."""
    try:
        registries.get(RegistryKind.ACTION_KINDS, option_id)
        return True
    except KeyError:
        pass
    try:
        option = registries.get(RegistryKind.OPTIONS, option_id)
    except KeyError:
        return False
    return bool(getattr(option.value, "action", ""))


def _network_action(
    module_ids: Sequence[str], option_ids: Sequence[str], registries: Registries,
) -> list[str]:
    named = any(
        module_id.startswith("networks.") or module_id.endswith(".network")
        for module_id in module_ids
    ) or any(option_id.endswith(".network") for option_id in option_ids)
    if not named or any(_is_action(registries, option_id) for option_id in option_ids):
        return []
    return [note("network_action",
                 "A profile that turns a network on must enable an action.")]


def _network_governor(
    module_ids: Sequence[str], option_ids: Sequence[str], settings: Mapping[str, object],
) -> list[str]:
    named = any(
        module_id.startswith("networks.") or module_id.endswith(".network")
        for module_id in module_ids
    ) or any(option_id.endswith(".network") for option_id in option_ids)
    if not named:
        return []
    return [
        f"A profile that turns a network on must set '{key}'."
        for key in _GOVERNOR_SETTINGS if key not in settings
    ]


def _chain(profile: Profile, profiles: Mapping[str, Profile]) -> tuple[list[Profile], str]:
    ordered: list[Profile] = []
    seen: set[str] = set()
    current = profile
    while True:
        if current.id in seen:
            return [], note("extends_chain", f"The extends chain is broken at '{current.id}'.")
        seen.add(current.id)
        ordered.append(current)
        if not current.extends:
            return list(reversed(ordered)), ""
        parent = profiles.get(current.extends)
        if parent is None or parent.id == current.id:
            target = current.extends or current.id
            return [], note("extends_chain", f"The extends chain is broken at '{target}'.")
        current = parent


def _merged(
    chain: Sequence[Profile],
) -> tuple[list[str], dict[str, bool], dict[str, object], list[str]]:
    modules: list[str] = []
    options: dict[str, bool] = {}
    settings: dict[str, object] = {}
    inputs: list[str] = []
    for item in chain:
        modules.extend(item.modules)
        for option_id in item.options_off:
            options[option_id] = False
        for option_id in item.options_on:
            options[option_id] = True
        settings.update(dict(item.settings))
        for key in item.inputs:
            if key not in inputs:
                inputs.append(key)
    return modules, options, settings, inputs


def _closure(named: Sequence[str], by_id: Mapping[str, ModuleInfo]) -> tuple[set[str], list[str]]:
    enabled: set[str] = set()
    missing: list[str] = []
    waiting = list(named)
    while waiting:
        module_id = waiting.pop()
        if module_id in enabled:
            continue
        module = by_id.get(module_id)
        if module is None:
            missing.append(note("is_not_installed", f"Module '{module_id}' is not installed."))
            enabled.add(module_id)
            continue
        enabled.add(module_id)
        waiting.extend(module.manifest.requires)
    return enabled, missing


def _owner(registries: Registries, entry_id: str) -> str | None:
    for kind in (RegistryKind.OPTIONS, RegistryKind.FLOORS, RegistryKind.SETTINGS):
        try:
            return registries.get(kind, entry_id).module
        except KeyError:
            continue
    return None


def _outside_model(registries: Registries, option_id: str) -> bool:
    if not option_id.startswith("model.provider."):
        return False
    try:
        entry = registries.get(RegistryKind.OPTIONS, option_id)
    except KeyError:
        return True
    return getattr(entry.value, "local", False) is not True


def _declared(module: ModuleInfo) -> tuple[list[tuple[str, Bilingual]], list[str]]:
    items, problems = declarations(module)
    found: list[tuple[str, Bilingual]] = []
    if problems:
        return found, list(problems)
    for kind, item in items:
        title = getattr(item, "title", None)
        if kind is RegistryKind.PROFILES and isinstance(getattr(item, "id", None), str):
            if not isinstance(title, Bilingual):
                return [], [note("no_bilingual_title",
                     f"{module.id}: profile '{item.id}' has no bilingual title")]
            found.append((item.id, title))
    return found, []


def _load_all(modules: Sequence[ModuleInfo]) -> tuple[dict[str, Profile], list[str]]:
    loaded: dict[str, Profile] = {}
    problems: list[str] = []
    for module in modules:
        declared, read_problems = _declared(module)
        problems.extend(read_problems)
        for profile_id, title in declared:
            path = module.path / "profiles" / f"{profile_id}.toml"
            if not path.is_file():
                continue
            profile = read_profile(path)
            if isinstance(profile, str):
                problems.append(with_module(module.id, profile))
                continue
            if profile.id != profile_id or profile.title != title:
                problems.append(note("does_not_match_its_file",
            f"{module.id}: profile '{profile_id}' does not match its file"))
                continue
            loaded[profile.id] = profile
    return loaded, problems


def _profile_report(
    module: ModuleInfo, installed: Sequence[ModuleInfo],
) -> tuple[list[str], list[object]]:
    """Refusals, then notices for stubs the profile turns on."""
    declared, problems = _declared(module)
    folder = module.path / "profiles"
    files = sorted(folder.glob("*.toml")) if folder.is_dir() else []
    expected = {f"{profile_id}.toml" for profile_id, _title in declared}
    for profile_id, _title in declared:
        if not (folder / f"{profile_id}.toml").is_file():
            problems.append(note("has_no_data_file",
            f"{module.id}: profile '{profile_id}' has no data file"))
    for path in files:
        if path.name not in expected:
            problems.append(note("is_not_registered",
            f"{module.id}: profile file '{path.name}' is not registered"))
    if problems:
        return problems, []
    if not declared and not files:
        return [note("no_profile", f"{module.id}: no profile")], []
    try:
        registries = build_registries(tuple(installed))
    except ConfigError as exc:
        return [f"{module.id}: profiles could not be checked: {exc}"], []
    loaded, load_problems = _load_all(installed)
    own = [item for item in load_problems if item.startswith(f"{module.id}:")]
    if own:
        return own, []
    out: list[str] = []
    notices: list[object] = []
    for profile_id, _title in declared:
        profile = loaded.get(profile_id)
        if profile is None:
            continue
        for item in examine_profile(profile, loaded, installed, registries):
            out.append(with_module(module.id, item))
        out.extend(off_bound_actions(module, profile, loaded, registries))
        out.extend(circuit_admits_nobody(module, profile, loaded))
        out.extend(private_approval_unset(module, profile, loaded, registries))
        out.extend(terms_unread(module, profile, loaded))
        notices.extend(profile_notices(profile, loaded, installed, registries))
    return out, notices


def _wired_outward(module: object, channel: bool) -> bool:
    """A wired adapter that can send: a channel's cards, or a network's bound action."""
    from kazsocial.kernel.options import Status
    from kazsocial.kernel.registry import declarations

    if not getattr(module, "path", None):
        return False
    found, _problems = declarations(module)
    if not any(
        kind is RegistryKind.OPTIONS and ".adapters." in getattr(item, "anchor", "")
        and item.status is Status.WIRED
        for kind, item in found
    ):
        return False
    if channel:
        return True
    try:
        kinds = importlib.import_module(f"{getattr(module, 'package', '')}.kinds")
    except ImportError:
        return False
    bound = getattr(kinds, "ACTION_METHODS", ())
    return bool(bound)


def terms_unread(
    module: object, profile: Profile, profiles: Mapping[str, Profile],
) -> list[Diagnostic]:
    """A module that can act outward, under a profile whose terms were not read."""
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.testing.support import adapter_subclasses

    chain, broken = _chain(profile, profiles)
    if broken:
        return []
    channel = bool(adapter_subclasses(module, ChannelPort)) or str(
        getattr(module, "id", "")).endswith(".channel")
    if not _wired_outward(module, channel):
        return []
    if terms_were_read(
        [notice for item in chain for notice in item.notices], network=not channel,
    ):
        return []
    return [note(
        "platform_terms_unread",
        f"{getattr(module, 'id', '')}: profile '{profile.id}' does not record that the "
        "platform's terms were read, and the module can act outward. It is not ready.",
    )]


def private_approval_unset(
    module: object, profile: Profile, profiles: Mapping[str, Profile], registries: Registries,
) -> list[Diagnostic]:
    """A network profile under which its module's private send can never leave.

    An unset ``governor.private_approval`` refuses every private send. A module
    with no private send action need not set it.
    """
    chain, broken = _chain(profile, profiles)
    if broken:
        return []
    named, _options, settings, _inputs = _merged(chain)
    setting = "governor.private_approval"
    if setting in settings or not any(
        item.startswith("networks.") or item.endswith(".network") for item in named
    ):
        return []
    try:
        kinds = importlib.import_module(f"{getattr(module, 'package', '')}.kinds")
    except ImportError:
        return []
    action = ", ".join(dict.fromkeys(
        str(item[0]) for item in getattr(kinds, "ACTION_METHODS", ()) or ()
        if isinstance(item, tuple) and len(item) == 3
        and action_visibility(registries, str(item[0])) == "private"
    ))
    if not action:
        return []
    return [note(
        "private_approval_unset",
        f"{getattr(module, 'id', '')}: profile '{profile.id}' leaves {setting} unset, "
        f"so the private action '{action}' can never send.",
        action=action,
    )]


def circuit_admits_nobody(
    module: object, profile: Profile, profiles: Mapping[str, Profile],
) -> list[Diagnostic]:
    """A profile whose circuit refuses every answer its own module binds.

    ``allowlist`` and ``closed`` admit only the people a circuit row names, and
    a profile file cannot carry a row. So a new organisation that applies it
    could never answer anyone who wrote.
    """
    chain, broken = _chain(profile, profiles)
    if broken:
        return []
    _named, _options, settings, _inputs = _merged(chain)
    mode = settings.get("governor.circuit.default")
    if mode not in _ADMITS_NO_AUTHOR:
        return []
    try:
        kinds = importlib.import_module(f"{getattr(module, 'package', '')}.kinds")
    except ImportError:
        return []
    action = ", ".join(dict.fromkeys(
        str(item[0]) for item in getattr(kinds, "ACTION_METHODS", ()) or ()
        if isinstance(item, tuple) and len(item) == 3 and item[2] in _ANSWERING_ROLES
    ))
    if not action:
        return []
    setting = "governor.circuit.default"
    return [Diagnostic(
        f"{getattr(module, 'id', '')}: profile '{profile.id}' sets {setting} to "
        f"'{mode}', which admits nobody who writes, so action '{action}' can never "
        f"run. Set {setting} to 'open'.",
        "circuit_admits_nobody",
        f"{getattr(module, 'id', '')}: الملف '{profile.id}' يضبط {setting} على "
        f"'{mode}'، وهي لا تقبل أحدا ممن يكتب، فلا يعمل الإجراء '{action}' أبدا. "
        f"اضبط {setting} على 'open'.",
        f"Set {setting} to 'open' in this profile. Keep governor.public_approval "
        "'required'. An organisation can tighten the circuit after it lists people.",
        f"اضبط {setting} على 'open' في هذا الملف. أبقِ governor.public_approval "
        "على 'required'. تستطيع الجهة تضييق الدائرة بعد أن تسمّي الأشخاص.",
        {"setting": setting, "mode": str(mode), "action": action},
    )]


def profile_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """File and registration problems, then the same refusals as the built-in validator."""
    problems, _notices = _profile_report(module, installed)
    return problems


def profile_notice_items(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[object]:
    """Stubs named when the module's profiles are checked. Not refusals."""
    _problems, notices = _profile_report(module, installed)
    return notices
