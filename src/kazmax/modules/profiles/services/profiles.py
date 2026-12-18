"""Load a profile, check it, and build the statement that applies it.

The kernel registries are passed in. This module does not import another
module. Nothing is written when a check fails.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from kazmax.kernel.errors import ConfigError
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.registry import RegistryKind, Registries, declarations, registries_at_start
from kazmax.modules.profiles.ports import (
    Notice,
    Profile,
    ProfileProblem,
    ProfileRefused,
    Resolved,
)

_SAFE = re.compile(r"[A-Za-z0-9_.]+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_VALUE_TYPES = frozenset({"token", "email", "integer", "boolean"})
_GOVERNOR_SETTINGS = ("governor.circuit.default", "governor.public_approval")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_KEYS = frozenset({
    "id", "version", "extends", "title_en", "title_ar",
    "modules", "options_on", "options_off", "settings", "notices", "inputs",
})


def _say(en: str, ar: str) -> Bilingual:
    return Bilingual(en, ar)


def _problem(code: str, message: Bilingual) -> ProfileProblem:
    return ProfileProblem(code, message)


def _unknown(entry_id: str) -> ProfileProblem:
    return _problem("unknown_id", _say(
        f"Unknown id '{entry_id}'.", f"المعرّف '{entry_id}' غير معروف."))


def _missing(module_id: str) -> ProfileProblem:
    return _problem("missing_module", _say(
        f"Module '{module_id}' is not installed.",
        f"الوحدة '{module_id}' غير مثبّتة."))


def _floor(entry_id: str) -> ProfileProblem:
    return _problem("floor_off", _say(
        f"A floor is not a choice: '{entry_id}'.",
        f"القاعدة ليست خيارا: '{entry_id}'."))


def _beyond(entry_id: str) -> ProfileProblem:
    return _problem("beyond_floor", _say(
        f"The setting '{entry_id}' is beyond its floor.",
        f"الإعداد '{entry_id}' يتجاوز قاعدته."))


def _held(entry_id: str, reason: Bilingual) -> ProfileProblem:
    return _problem("held", _say(
        f"'{entry_id}' stays off until the network answers. {reason.en}",
        f"'{entry_id}' يبقى متوقفا حتى تجيب الشبكة. {reason.ar}"))


def _outside(entry_id: str) -> ProfileProblem:
    return _problem("outside_model", _say(
        f"An outside model is not on by default: '{entry_id}'.",
        f"النموذج الخارجي ليس مفعلا في الأصل: '{entry_id}'."))


def _broken(entry_id: str) -> ProfileProblem:
    return _problem("broken_extends", _say(
        f"The extends chain is broken at '{entry_id}'.",
        f"سلسلة التمديد مقطوعة عند '{entry_id}'."))


def _needs(option_id: str, module_id: str) -> ProfileProblem:
    return _problem("needs_module", _say(
        f"Option '{option_id}' needs module '{module_id}'.",
        f"الخيار '{option_id}' يحتاج إلى الوحدة '{module_id}'."))


def _module_required(module_id: str, by: str) -> ProfileProblem:
    return _problem("module_required", _say(
        f"Module '{module_id}' cannot be turned off while '{by}' requires it.",
        f"لا يمكن إيقاف الوحدة '{module_id}' بينما الوحدة '{by}' تحتاج إليها."))


def _strings(value: object, key: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ProfileRefused(_problem("unknown_key", _say(
            f"Profile key '{key}' must be a list of text.",
            f"مفتاح الملف '{key}' يجب أن يكون قائمة نصوص.")))
    return tuple(value)


def load_registered(modules: Sequence[ModuleInfo]) -> dict[str, Profile]:
    """Every profile the installed modules register, keyed by id."""
    loaded: dict[str, Profile] = {}
    for module in modules:
        items, read_problems = declarations(module)
        if read_problems:
            raise ProfileRefused(_problem("unknown_key", _say(
                read_problems[0], "تعذّرت قراءة تصريحات الوحدة.")))
        for kind, item in items:
            if kind is not RegistryKind.PROFILES:
                continue
            path = module.path / "profiles" / f"{item.id}.toml"
            if not path.is_file():
                raise ProfileRefused(_problem("missing_module", _say(
                    f"Profile '{item.id}' has no data file.",
                    f"الملف '{item.id}' بلا ملف بيانات.")))
            profile = load_profile(path)
            title = getattr(item, "title", None)
            if profile.id != item.id or profile.title != title:
                raise ProfileRefused(_problem("unknown_id", _say(
                    f"Profile '{item.id}' does not match its file.",
                    f"الملف '{item.id}' لا يطابق ملفه.")))
            loaded[profile.id] = profile
    return loaded


def load_profile(path: Path) -> Profile:
    """Read one profile file. The id in the file is the profile id."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ProfileRefused(_problem("unknown_key", _say(
            f"Profile file '{path.name}' is not valid TOML.",
            f"ملف الملف '{path.name}' ليس TOML صالحا."))) from exc
    if not isinstance(data, dict):
        raise ProfileRefused(_problem("unknown_key", _say(
            "A profile file must be a table.", "ملف التعريف يجب أن يكون جدولا.")))
    unknown = sorted(set(data) - _KEYS)
    if unknown:
        raise ProfileRefused(_problem("unknown_key", _say(
            f"Unknown profile key '{unknown[0]}'.",
            f"مفتاح ملف غير معروف '{unknown[0]}'.")))
    for key in ("id", "title_en", "title_ar"):
        if not isinstance(data.get(key), str) or not str(data.get(key)).strip():
            raise ProfileRefused(_problem("unknown_key", _say(
                f"Profile key '{key}' is missing.", f"مفتاح الملف '{key}' ناقص.")))
    version = data.get("version", "")
    if isinstance(version, bool) or not isinstance(version, (str, int)):
        raise ProfileRefused(_problem("unknown_key", _say(
            "Profile version must be text.", "إصدار الملف يجب أن يكون نصا.")))
    try:
        title = Bilingual(str(data["title_en"]), str(data["title_ar"]))
    except ValueError as exc:
        raise ProfileRefused(_problem("unknown_key", _say(
            "The profile title needs English and Arabic.",
            "عنوان الملف يحتاج إلى الإنجليزية والعربية."))) from exc
    notices = []
    for item in data.get("notices", []):
        if not isinstance(item, dict):
            raise ProfileRefused(_problem("unknown_key", _say(
                "A notice must be a table.", "التنبيه يجب أن يكون جدولا.")))
        try:
            text = Bilingual(str(item.get("en", "")), str(item.get("ar", "")))
        except ValueError as exc:
            raise ProfileRefused(_problem("unknown_key", _say(
                "A notice needs English and Arabic.",
                "التنبيه يحتاج إلى الإنجليزية والعربية."))) from exc
        source = item.get("source", "")
        if not isinstance(source, str):
            raise ProfileRefused(_problem("unknown_key", _say(
                "A notice source must be text.", "مصدر التنبيه يجب أن يكون نصا.")))
        notices.append(Notice(text, source))
    settings_raw = data.get("settings", {})
    if not isinstance(settings_raw, dict):
        raise ProfileRefused(_problem("unknown_key", _say(
            "Profile settings must be a table.", "إعدادات الملف يجب أن تكون جدولا.")))
    extends = data.get("extends", "")
    if not isinstance(extends, str):
        raise ProfileRefused(_problem("unknown_key", _say(
            "Profile extends must be text.", "تمديد الملف يجب أن يكون نصا.")))
    return Profile(
        str(data["id"]), title, str(version), extends,
        _strings(data.get("modules", []), "modules"),
        _strings(data.get("options_on", []), "options_on"),
        _strings(data.get("options_off", []), "options_off"),
        tuple(settings_raw.items()),
        tuple(notices),
        _strings(data.get("inputs", []), "inputs"),
    )


def _chain(profile: Profile, profiles: Mapping[str, Profile]) -> tuple[Profile, ...] | ProfileProblem:
    ordered: list[Profile] = []
    seen: set[str] = set()
    current = profile
    while True:
        if current.id in seen:
            return _broken(current.id)
        seen.add(current.id)
        ordered.append(current)
        if not current.extends:
            return tuple(reversed(ordered))
        parent = profiles.get(current.extends)
        if parent is None or parent.id == current.id:
            return _broken(current.extends or current.id)
        current = parent


def _merged(
    chain: Sequence[Profile],
) -> tuple[list[str], dict[str, bool], dict[str, object], list[Notice], list[str]]:
    modules: list[str] = []
    options: dict[str, bool] = {}
    settings: dict[str, object] = {}
    notices: list[Notice] = []
    inputs: list[str] = []
    for item in chain:
        modules.extend(item.modules)
        for option_id in item.options_off:
            options[option_id] = False
        for option_id in item.options_on:
            options[option_id] = True
        settings.update(dict(item.settings))
        notices.extend(item.notices)
        for key in item.inputs:
            if key not in inputs:
                inputs.append(key)
    return modules, options, settings, notices, inputs


def _closure(named: Sequence[str], by_id: Mapping[str, ModuleInfo]) -> tuple[set[str], list[ProfileProblem]]:
    enabled: set[str] = set()
    missing: list[ProfileProblem] = []
    waiting = list(named)
    while waiting:
        module_id = waiting.pop()
        if module_id in enabled:
            continue
        module = by_id.get(module_id)
        if module is None:
            missing.append(_missing(module_id))
            enabled.add(module_id)
            continue
        enabled.add(module_id)
        waiting.extend(module.manifest.requires)
    return enabled, missing


def _known(registries: Registries, kind: RegistryKind) -> set[str]:
    return set(registries.ids(kind))


def _held_map(registries: Registries) -> dict[str, Bilingual]:
    """Held ids and the reason each owning module declared."""
    found: dict[str, Bilingual] = {}
    for entry in registries.entries:
        if entry.kind is not RegistryKind.HELD:
            continue
        title = getattr(entry.value, "title", None)
        if isinstance(title, Bilingual):
            found[entry.id] = title
    return found


def _floor_ids(registries: Registries) -> set[str]:
    return {entry.id for entry in registries.entries if entry.kind is RegistryKind.FLOORS}


def _owner(registries: Registries, entry_id: str) -> str | None:
    for kind in (RegistryKind.OPTIONS, RegistryKind.FLOORS, RegistryKind.SETTINGS):
        try:
            return registries.get(kind, entry_id).module
        except KeyError:
            continue
    return None


def _outside_model(registries: Registries, option_id: str) -> bool:
    """A model provider is outside unless its option says it runs here.

    An id that is not registered is outside. ``local`` false is outside,
    including a provider whose endpoint is not known.
    """
    if not option_id.startswith("model.provider."):
        return False
    try:
        entry = registries.get(RegistryKind.OPTIONS, option_id)
    except KeyError:
        return True
    return getattr(entry.value, "local", False) is not True


def _beyond_value(registries: Registries, key: str, value: object) -> bool:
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


def _declared_type(registries: Registries, key: str) -> str:
    """The setting's value type. A bound with no type is an integer.

    A string with no declared type stays a token. The token pattern is
    ``_SAFE`` and is not widened for an email.
    """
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


def _bad_type(registries: Registries, key: str) -> ProfileProblem:
    kind = _declared_type(registries, key)
    if kind == "email":
        return _problem("bad_type", _say(
            f"The setting '{key}' is not a valid email.",
            f"الإعداد '{key}' ليس بريدا صالحا."))
    try:
        entry = registries.get(RegistryKind.SETTINGS, key)
    except KeyError:
        entry = None
    choices = tuple(getattr(entry.value, "choices", ()) or ()) if entry is not None else ()
    if kind == "token" and choices:
        listed = ", ".join(choices)
        return _problem("bad_type", _say(
            f"The setting '{key}' must be one of: {listed}.",
            f"الإعداد '{key}' يجب أن يكون أحد: {listed}."))
    if kind == "token":
        return _problem("bad_type", _say(
            f"The setting '{key}' is not a token of its declared type.",
            f"الإعداد '{key}' ليس رمزا من نوعه المعلن."))
    return _problem("bad_type", _say(
        f"The setting '{key}' does not match its declared type.",
        f"الإعداد '{key}' لا يطابق نوعه المعلن."))


def _type_ok(registries: Registries, key: str, value: object) -> bool:
    kind = _declared_type(registries, key)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return not isinstance(value, bool) and isinstance(value, int)
    if kind == "email":
        return isinstance(value, str) and _EMAIL.fullmatch(value) is not None
    if kind == "token":
        if not isinstance(value, str) or _SAFE.fullmatch(value) is None:
            return False
        try:
            entry = registries.get(RegistryKind.SETTINGS, key)
        except KeyError:
            return True
        choices = tuple(getattr(entry.value, "choices", ()) or ())
        return not choices or value in choices
    return False


def setting_refusal(registries: Registries, key: str, value: object) -> ProfileProblem | None:
    """The floor or the declared type refuses *value*. None when it fits."""
    if _beyond_value(registries, key, value):
        return _beyond(key)
    if not _type_ok(registries, key, value):
        return _bad_type(registries, key)
    return None


def _names_network(module_ids: Sequence[str], option_ids: Sequence[str]) -> bool:
    if any(module_id.startswith("networks.") or module_id.endswith(".network") for module_id in module_ids):
        return True
    return any(option_id.endswith(".network") for option_id in option_ids)


def network_governor_problems(
    module_ids: Sequence[str],
    option_ids: Sequence[str],
    settings: Mapping[str, object],
) -> tuple[ProfileProblem, ...]:
    """A profile that turns a network on must set the circuit and the approval."""
    if not _names_network(module_ids, option_ids):
        return ()
    found: list[ProfileProblem] = []
    for key in _GOVERNOR_SETTINGS:
        if key not in settings:
            found.append(_problem("network_governor", _say(
                f"A profile that turns a network on must set '{key}'.",
                f"ملف تعريف يشغّل شبكة يجب أن يضبط '{key}'.")))
    return tuple(found)


def empty_profile_problem(
    module_ids: Sequence[str], option_ids: Sequence[str],
) -> ProfileProblem | None:
    """A profile that turns no module and no option on is refused."""
    if module_ids or option_ids:
        return None
    return _problem("turns_on_nothing", _say(
        "A profile that turns nothing on is refused.",
        "يُرفض ملف تعريف لا يشغّل شيئا."))


def examine(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
) -> tuple[tuple[ProfileProblem, ...], Resolved | None]:
    """The problems in *profile*, and the resolved set when there are none.

    The resolved set is absent when anything is refused, so it cannot be applied.
    """
    chain = _chain(profile, profiles)
    if isinstance(chain, ProfileProblem):
        return (chain,), None
    named, options, settings, notices, inputs = _merged(chain)
    by_id = {module.id: module for module in modules}
    enabled, missing = _closure(named, by_id)
    floors = _floor_ids(registries)
    held = _held_map(registries)
    option_ids = _known(registries, RegistryKind.OPTIONS)
    setting_ids = _known(registries, RegistryKind.SETTINGS)
    found: list[ProfileProblem] = list(missing)
    on = sorted(option_id for option_id, enabled_flag in options.items() if enabled_flag)
    off = sorted(option_id for option_id, enabled_flag in options.items() if not enabled_flag)
    for option_id in on:
        if option_id in held:
            found.append(_held(option_id, held[option_id]))
        elif _outside_model(registries, option_id):
            found.append(_outside(option_id))
        elif option_id not in option_ids and option_id not in floors:
            found.append(_unknown(option_id))
    for option_id in off:
        if option_id in floors:
            found.append(_floor(option_id))
        elif option_id not in option_ids:
            found.append(_unknown(option_id))
    present = {module_id for module_id in enabled if module_id in by_id}
    for option_id in on:
        if option_id in held or _outside_model(registries, option_id):
            continue
        owner = _owner(registries, option_id)
        if owner is not None and owner not in present:
            found.append(_needs(option_id, owner))
    floor_on = sorted(
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module in present and entry.id not in off
    )
    for key in settings:
        if key not in setting_ids:
            found.append(_unknown(key))
            continue
        owner = _owner(registries, key)
        if owner is not None and owner not in present:
            found.append(_needs(key, owner))
            continue
        refusal = setting_refusal(registries, key, settings[key])
        if refusal is not None:
            found.append(refusal)
    for key in inputs:
        if key not in setting_ids:
            found.append(_unknown(key))
            continue
        owner = _owner(registries, key)
        if owner is not None and owner not in present:
            found.append(_needs(key, owner))
    found.extend(network_governor_problems(named, on, settings))
    empty = empty_profile_problem(named, on)
    if empty is not None:
        found.append(empty)
    if found:
        return tuple(found), None
    resolved_on = tuple(sorted(set(on) | set(floor_on)))
    stored_on = tuple(sorted(set(on) - floors))
    resolved = Resolved(
        profile.id,
        profile.version,
        tuple(sorted(present)),
        resolved_on,
        stored_on,
        tuple(off),
        tuple(sorted(settings.items())),
        tuple(notices),
        tuple(inputs),
    )
    return (), resolved


def problems(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
) -> tuple[ProfileProblem, ...]:
    """The reasons *profile* is refused. Empty when it can be applied."""
    found, _resolved = examine(profile, profiles, modules, registries)
    return found


def _missing_input(key: str) -> ProfileProblem:
    return _problem("missing_input", _say(
        f"The installer must supply '{key}'.",
        f"يجب على المثبّت تقديم '{key}'."))


def apply_profile(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
    tenant_id: str,
    write: Callable[[str], None],
    *,
    reset: bool = False,
    supplied: Mapping[str, object] | None = None,
) -> Resolved:
    """Write *profile* for one organisation. A refusal writes nothing.

    ``reset`` replaces an install that is already there. Without it the
    database refuses a second profile. The message says to apply one profile
    with reset true. Reset replaces every module and option choice. Two
    network profiles are not merged.
    ``supplied`` fills the inputs the profile declares. A missing one refuses.
    """
    found, resolved = examine(profile, profiles, modules, registries)
    if found or resolved is None:
        raise ProfileRefused(found[0])
    given = dict(supplied or {})
    extra = sorted(set(given) - set(resolved.inputs))
    if extra:
        raise ProfileRefused(_unknown(extra[0]))
    missing = [key for key in resolved.inputs if key not in given]
    if missing:
        raise ProfileRefused(_missing_input(missing[0]))
    for key, value in given.items():
        refusal = setting_refusal(registries, key, value)
        if refusal is not None:
            raise ProfileRefused(refusal)
    if given:
        merged = dict(resolved.settings)
        merged.update(given)
        resolved = replace(resolved, settings=tuple(sorted(merged.items())))
    write(application_sql(resolved, tenant_id, reset, modules))
    return resolved


def _sql_list(items: Sequence[str]) -> str:
    if not items:
        return "array[]::text[]"
    for item in items:
        if not _SAFE.fullmatch(item):
            raise ProfileRefused(_unknown(item))
    body = ", ".join(f"'{item}'" for item in items)
    return f"array[{body}]"


def _encoded_setting(key: str, value: object) -> str:
    """One JSON value. A string is already accepted for its declared type."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str) and "'" not in value and '"' not in value and "\\" not in value:
        return f'"{value}"'
    raise ProfileRefused(_beyond(key))


def _sql_settings(settings: Sequence[tuple[str, object]]) -> str:
    if not settings:
        return "'{}'::jsonb"
    parts = []
    for key, value in settings:
        if not _SAFE.fullmatch(key):
            raise ProfileRefused(_unknown(key))
        parts.append(f'"{key}": {_encoded_setting(key, value)}')
    return "'{" + ", ".join(parts) + "}'::jsonb"


def application_sql(
    resolved: Resolved,
    tenant_id: str,
    reset: bool = False,
    installed: Sequence[ModuleInfo] | None = None,
) -> str:
    """The statement that records *resolved* for *tenant_id*. It does not run it.

    ``reset`` false refuses when an install is already there, and writes nothing.
    ``installed`` is the modules the caller has. The database refuses when they
    differ from the modules the rules were installed from.
    """
    if not _UUID.fullmatch(tenant_id):
        raise ProfileRefused(_problem("unknown_id", _say(
            "The organisation id is not valid.", "معرّف الجهة غير صالح.")))
    for value in (resolved.id, resolved.version):
        if not _SAFE.fullmatch(value):
            raise ProfileRefused(_unknown(value))
    modules = _sql_list(resolved.modules)
    turned_on = _sql_list(resolved.stored_options)
    turned_off = _sql_list(resolved.options_off)
    settings = _sql_settings(resolved.settings)
    flag = "true" if reset else "false"
    present = _installed_json(installed or ())
    return (
        f"select kazmax_apply_profile('{tenant_id}', '{resolved.id}', "
        f"'{resolved.version}', {modules}, {turned_on}, {turned_off}, "
        f"{settings}, {flag}, {present});"
    )


def _tenant(tenant_id: str) -> None:
    if not _UUID.fullmatch(tenant_id):
        raise ProfileRefused(_problem("unknown_id", _say(
            "The organisation id is not valid.", "معرّف الجهة غير صالح.")))


def _lock_problem(registries: Registries, option_id: str, enabled: bool) -> ProfileProblem | None:
    """A floor is never a stored choice. A held option cannot be turned on."""
    if option_id in _floor_ids(registries):
        return _floor(option_id)
    held = _held_map(registries)
    if enabled and option_id in held:
        return _held(option_id, held[option_id])
    return None


def _required_problem(
    modules: Sequence[ModuleInfo], enabled_ids: Collection[str], module_id: str, enabled: bool,
) -> ProfileProblem | None:
    """An enabled module keeps the modules it requires."""
    if enabled:
        return None
    for module in modules:
        if module.id == module_id or module.id not in enabled_ids:
            continue
        if module_id in module.manifest.requires:
            return _module_required(module_id, module.id)
    return None


def choice_sql(registries: Registries, tenant_id: str, option_id: str, enabled: bool) -> str:
    """SQL for one organisation option. A floor or a held option raises and writes nothing."""
    _tenant(tenant_id)
    if not _SAFE.fullmatch(option_id):
        raise ProfileRefused(_unknown(option_id))
    problem = _lock_problem(registries, option_id, enabled)
    if problem is not None:
        raise ProfileRefused(problem)
    flag = "true" if enabled else "false"
    return (
        "insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{tenant_id}', '{option_id}', {flag}) "
        "on conflict (tenant_id, option_id) do update set enabled = excluded.enabled;"
    )


def module_choice_sql(
    modules: Sequence[ModuleInfo],
    enabled_ids: Collection[str],
    tenant_id: str,
    module_id: str,
    enabled: bool,
) -> str:
    """SQL that turns one module on or off. A required module raises and writes nothing."""
    _tenant(tenant_id)
    if not _SAFE.fullmatch(module_id):
        raise ProfileRefused(_unknown(module_id))
    problem = _required_problem(modules, enabled_ids, module_id, enabled)
    if problem is not None:
        raise ProfileRefused(problem)
    flag = "true" if enabled else "false"
    return (
        "update profile_modules set enabled = "
        f"{flag} where tenant_id = '{tenant_id}' and module_id = '{module_id}';"
    )


def setting_choice_sql(registries: Registries, tenant_id: str, key: str, value: object) -> str:
    """SQL for one organisation setting. A value beyond its floor raises and writes nothing."""
    _tenant(tenant_id)
    if not _SAFE.fullmatch(key):
        raise ProfileRefused(_unknown(key))
    refusal = setting_refusal(registries, key, value)
    if refusal is not None:
        raise ProfileRefused(refusal)
    if isinstance(value, bool):
        literal = "to_jsonb(true)" if value else "to_jsonb(false)"
    elif isinstance(value, int):
        literal = f"to_jsonb({value})"
    elif isinstance(value, str) and "'" not in value and '"' not in value and "\\" not in value:
        literal = f"to_jsonb('{value}'::text)"
    else:
        raise ProfileRefused(_beyond(key))
    return (
        "insert into tenant_settings (id, tenant_id, key, value) "
        f"values (gen_random_uuid(), '{tenant_id}', '{key}', {literal}) "
        "on conflict (tenant_id, key) do update set value = excluded.value;"
    )


class StartRefused(ConfigError):
    """A start step failed. The process must not serve."""


class RulesDb(Protocol):
    """The statements that install the rules and read them back. Not a migration."""

    async def execute(self, sql: str) -> None:
        """Run one statement."""

    async def fetch_text(self, sql: str) -> str:
        """The text of one selected value."""


def _installed_modules(modules: Sequence[ModuleInfo] | None) -> tuple[ModuleInfo, ...]:
    """*modules*, or the modules installed in this process, entry points included."""
    if modules is not None:
        return tuple(modules)
    from kazmax.kernel import loader

    return loader.find_modules()


async def refuse_unless_current(db: RulesDb, modules: Sequence[ModuleInfo] | None = None) -> None:
    """Refuse when the install row is missing, its digest differs, or its modules differ.

    A stale or missing install does not count as ready. The database raises on
    the same stale digest. This check is what a start uses before it serves.
    """
    installed = _installed_modules(modules)
    expected = _installed_json(installed)
    state = await db.fetch_text(
        "select case "
        "when (select count(*) from profile_rule_installs) <> 1 then 'missing' "
        "when (select digest from profile_rule_installs) is distinct from kazmax_rules_digest() "
        "then 'stale' "
        "when (select modules from profile_rule_installs) is distinct from "
        f"kazmax_rules_modules({expected}) then 'stale' "
        "else 'ok' end"
    )
    if state.strip() != "ok":
        raise ProfileRefused(_problem("rules", _say(
            "The rules are stale or were not installed.",
            "القواعد بائدة أو غير مثبتة.",
        )))


async def install_rules_at_start(
    db: RulesDb, modules: Sequence[ModuleInfo] | None = None,
) -> None:
    """Install the rules from the registries, then refuse unless that install is current.

    A real start calls this after the migration runner upgrades. The registries
    include the ``kazmax.modules`` entry points. A failed statement or a row
    that does not match the registries raises, and the caller must not serve.
    """
    installed = _installed_modules(modules)
    registries = registries_at_start(installed)
    await db.execute(install_rules(registries, installed))
    await refuse_unless_current(db, installed)


def install_rules(registries: Registries, modules: Sequence[ModuleInfo]) -> str:
    """Replace the lock, requirement and bound rows from the registries and the manifests.

    An outside module reaches those tables by declaring ``FLOORS``, ``HELD``
    and ``PUBLIC_ACTIONS``, by naming ``requires`` in its manifest, and by
    setting ``minimum`` or ``maximum`` on a setting. ``registries_at_start``
    includes the ``kazmax.modules`` entry points, and the next call inserts
    those ids. The migration does not name them.
    """
    locks: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for entry in registries.entries:
        if entry.kind is RegistryKind.FLOORS:
            kind = "floor"
        elif entry.kind is RegistryKind.HELD:
            kind = "held"
        else:
            continue
        if entry.id in seen:
            continue
        seen.add(entry.id)
        locks.append((entry.id, entry.module, kind))
    edges: list[tuple[str, str]] = []
    seen_edges: set[tuple[str, str]] = set()
    for module in modules:
        for dep in module.manifest.requires:
            edge = (module.id, dep)
            if edge not in seen_edges:
                seen_edges.add(edge)
                edges.append(edge)
    bounds: list[tuple[str, int | None, int | None, str]] = []
    for entry in registries.entries:
        if entry.kind is not RegistryKind.SETTINGS:
            continue
        minimum = getattr(entry.value, "minimum", None)
        maximum = getattr(entry.value, "maximum", None)
        if not isinstance(minimum, int):
            minimum = None
        if not isinstance(maximum, int):
            maximum = None
        value_type = getattr(entry.value, "value_type", "") or ""
        if value_type not in _VALUE_TYPES:
            value_type = ""
        if not value_type:
            if minimum is None and maximum is None:
                continue
            value_type = "integer"
        bounds.append((entry.id, minimum, maximum, value_type))
    public = [
        (entry.id, entry.module)
        for entry in registries.entries
        if entry.kind is RegistryKind.PUBLIC_ACTIONS
    ]
    return _rules_sql(locks, edges, bounds, public, modules)


def _json_text(value: str) -> str:
    if not _SAFE.fullmatch(value):
        raise ProfileRefused(_unknown(value))
    return '"' + value + '"'


def _json_array(items: Sequence[str]) -> str:
    return "'[" + ",".join(items) + "]'::jsonb"


def _installed_json(modules: Sequence[ModuleInfo]) -> str:
    items = []
    for module in sorted(modules, key=lambda item: item.id):
        items.append(
            "{" + _json_text("id") + ":" + _json_text(module.id)
            + "," + _json_text("version") + ":" + _json_text(module.manifest.version) + "}"
        )
    return _json_array(items)


def _rules_sql(
    locks: Sequence[tuple[str, str, str]],
    edges: Sequence[tuple[str, str]],
    bounds: Sequence[tuple[str, int | None, int | None, str]],
    public: Sequence[tuple[str, str]],
    modules: Sequence[ModuleInfo],
) -> str:
    """One statement. The database replaces all four sets together or nothing."""
    lock_items = [
        "{" + _json_text("entry_id") + ":" + _json_text(entry)
        + "," + _json_text("module_id") + ":" + _json_text(module)
        + "," + _json_text("kind") + ":" + _json_text(kind) + "}"
        for entry, module, kind in sorted(locks)
    ]
    edge_items = [
        "{" + _json_text("module_id") + ":" + _json_text(module)
        + "," + _json_text("requires_id") + ":" + _json_text(dep) + "}"
        for module, dep in sorted(edges)
    ]
    bound_items = []
    for key, minimum, maximum, value_type in sorted(bounds, key=lambda item: item[0]):
        low = "null" if minimum is None else str(minimum)
        high = "null" if maximum is None else str(maximum)
        bound_items.append(
            "{" + _json_text("key") + ":" + _json_text(key)
            + "," + _json_text("minimum") + ":" + low
            + "," + _json_text("maximum") + ":" + high
            + "," + _json_text("value_type") + ":" + _json_text(value_type) + "}"
        )
    seen_public: set[str] = set()
    public_items = []
    for action_id, module_id in sorted(public):
        if action_id in seen_public:
            continue
        seen_public.add(action_id)
        public_items.append(
            "{" + _json_text("action_id") + ":" + _json_text(action_id)
            + "," + _json_text("module_id") + ":" + _json_text(module_id) + "}"
        )
    return (
        "select kazmax_install_rules("
        + _json_array(lock_items) + ", "
        + _json_array(edge_items) + ", "
        + _json_array(bound_items) + ", "
        + _json_array(public_items) + ", "
        + _installed_json(modules) + ");\n"
    )
