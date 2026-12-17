"""Load a profile, check it, and build the statement that applies it.

The kernel registries are passed in. This module does not import another
module. Nothing is written when a check fails.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.registry import RegistryKind, Registries, declarations
from kazmax.modules.profiles.ports import (
    Notice,
    Profile,
    ProfileProblem,
    ProfileRefused,
    Resolved,
)

_SAFE = re.compile(r"[A-Za-z0-9_.]+")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_KEYS = frozenset({
    "id", "version", "extends", "title_en", "title_ar",
    "modules", "options_on", "options_off", "settings", "notices",
})

#: Model options that run on the organisation's own machine.
#: Any other ``model.provider.*`` is an outside model and is not a default.
LOCAL_MODELS = frozenset({
    "model.provider.ollama",
    "model.provider.vllm",
    "model.provider.llamacpp",
    "model.provider.lmstudio",
    "model.provider.faster_whisper",
})

#: Options that stay off until X answers. One list, each with its reason.
HELD_UNTIL_ANSWERED: tuple[tuple[str, Bilingual], ...] = (
    ("x.workflow.monitor.competitor", Bilingual(
        "A public company account is not watched without its consent until X answers.",
        "لا يُراقَب حساب شركة عام دون موافقته حتى يجيب X.")),
    ("x.workflow.lists.members", Bilingual(
        "The members of a list are read live and stored nowhere, until X answers.",
        "يُقرأ أعضاء القائمة مباشرة ولا يُحفظون، حتى يجيب X.")),
    ("x.workflow.spaces.get", Bilingual(
        "The host list of a Space is a live read of people, until X answers.",
        "قائمة مضيفي المساحة قراءة مباشرة لأشخاص، حتى يجيب X.")),
    ("x.workflow.draft.from_link", Bilingual(
        "A draft from one post opened by its link stays off until X answers.",
        "مسودة من منشور يُفتح برابطه تبقى متوقفة حتى يجيب X.")),
)
_HELD = dict(HELD_UNTIL_ANSWERED)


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
        f"A profile cannot turn off the floor '{entry_id}'.",
        f"لا يمكن للملف إيقاف القاعدة '{entry_id}'."))


def _beyond(entry_id: str) -> ProfileProblem:
    return _problem("beyond_floor", _say(
        f"The setting '{entry_id}' is beyond its floor.",
        f"الإعداد '{entry_id}' يتجاوز قاعدته."))


def _held(entry_id: str) -> ProfileProblem:
    reason = _HELD[entry_id]
    return _problem("held", _say(
        f"'{entry_id}' stays off until X answers. {reason.en}",
        f"'{entry_id}' يبقى متوقفا حتى يجيب X. {reason.ar}"))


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


def _merged(chain: Sequence[Profile]) -> tuple[list[str], dict[str, bool], dict[str, object], list[Notice]]:
    modules: list[str] = []
    options: dict[str, bool] = {}
    settings: dict[str, object] = {}
    notices: list[Notice] = []
    for item in chain:
        modules.extend(item.modules)
        for option_id in item.options_off:
            options[option_id] = False
        for option_id in item.options_on:
            options[option_id] = True
        settings.update(dict(item.settings))
        notices.extend(item.notices)
    return modules, options, settings, notices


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


def _owner(registries: Registries, entry_id: str) -> str | None:
    for kind in (RegistryKind.OPTIONS, RegistryKind.FLOORS, RegistryKind.SETTINGS):
        try:
            return registries.get(kind, entry_id).module
        except KeyError:
            continue
    return None


def _outside_model(option_id: str) -> bool:
    return option_id.startswith("model.provider.") and option_id not in LOCAL_MODELS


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
    named, options, settings, notices = _merged(chain)
    by_id = {module.id: module for module in modules}
    enabled, missing = _closure(named, by_id)
    floors = {
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.FLOORS
    }
    option_ids = _known(registries, RegistryKind.OPTIONS)
    setting_ids = _known(registries, RegistryKind.SETTINGS)
    found: list[ProfileProblem] = list(missing)
    on = sorted(option_id for option_id, enabled_flag in options.items() if enabled_flag)
    off = sorted(option_id for option_id, enabled_flag in options.items() if not enabled_flag)
    for option_id in on:
        if option_id in _HELD:
            found.append(_held(option_id))
        elif _outside_model(option_id):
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
        if option_id in _HELD or _outside_model(option_id):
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
        elif _beyond_value(registries, key, settings[key]):
            found.append(_beyond(key))
    if found:
        return tuple(found), None
    resolved_on = tuple(sorted(set(on) | set(floor_on)))
    resolved = Resolved(
        profile.id,
        profile.version,
        tuple(sorted(present)),
        resolved_on,
        tuple(off),
        tuple(sorted(settings.items())),
        tuple(notices),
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


def apply_profile(
    profile: Profile,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
    tenant_id: str,
    write: Callable[[str], None],
) -> Resolved:
    """Write *profile* for one organisation. A refusal writes nothing."""
    found, resolved = examine(profile, profiles, modules, registries)
    if found or resolved is None:
        raise ProfileRefused(found[0])
    write(application_sql(resolved, tenant_id))
    return resolved


def _sql_list(items: Sequence[str]) -> str:
    if not items:
        return "array[]::text[]"
    for item in items:
        if not _SAFE.fullmatch(item):
            raise ProfileRefused(_unknown(item))
    body = ", ".join(f"'{item}'" for item in items)
    return f"array[{body}]"


def _sql_settings(settings: Sequence[tuple[str, object]]) -> str:
    if not settings:
        return "'{}'::jsonb"
    parts = []
    for key, value in settings:
        if not _SAFE.fullmatch(key):
            raise ProfileRefused(_unknown(key))
        if isinstance(value, bool):
            encoded = "true" if value else "false"
        elif isinstance(value, int):
            encoded = str(value)
        elif isinstance(value, str) and _SAFE.fullmatch(value):
            encoded = f'"{value}"'
        else:
            raise ProfileRefused(_beyond(key))
        parts.append(f'"{key}": {encoded}')
    return "'{" + ", ".join(parts) + "}'::jsonb"


def application_sql(resolved: Resolved, tenant_id: str) -> str:
    """The statement that records *resolved* for *tenant_id*. It does not run it."""
    if not _UUID.fullmatch(tenant_id):
        raise ProfileRefused(_problem("unknown_id", _say(
            "The organisation id is not valid.", "معرّف الجهة غير صالح.")))
    for value in (resolved.id, resolved.version):
        if not _SAFE.fullmatch(value):
            raise ProfileRefused(_unknown(value))
    modules = _sql_list(resolved.modules)
    turned_on = _sql_list(resolved.options_on)
    turned_off = _sql_list(resolved.options_off)
    settings = _sql_settings(resolved.settings)
    return (
        "do $$\nbegin\n"
        f"    perform kazmax_apply_profile('{tenant_id}', '{resolved.id}', "
        f"'{resolved.version}', {modules}, {turned_on}, {turned_off}, {settings});\n"
        "end $$;"
    )
