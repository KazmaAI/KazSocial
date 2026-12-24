"""Load a profile, check it, and build the statement that applies it.

The kernel registries are passed in. This module does not import another
module. Nothing is written when a check fails. Adding a module reuses these
checks. It does not replace the choices an organisation already made.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.registry import (
    Registries, RegistryKind, declarations, registries_at_start, terms_read_value,
)
from kazsocial.modules.profiles.ports import (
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
        read = terms_read_value(item.get("terms_read"))
        if read is None:
            raise ProfileRefused(_problem("unknown_key", _say(
                "A notice's terms_read is a date (YYYY-MM-DD) or false.",
                "قيمة terms_read في التنبيه تاريخ (YYYY-MM-DD) أو false.")))
        notices.append(Notice(text, source, terms_read=read))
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


#: The settings whose declared choices are listed from the loosest to the strictest.
_STRICTNESS = {
    "governor.public_approval": ("none", "required"),
    "governor.private_approval": ("none", "required"),
    "governor.circuit.default": ("open", "allowlist", "closed"),
}


def change_refusal(
    profile_id: str, profiles: Mapping[str, Profile], registries: Registries,
    key: str, value: object,
) -> ProfileProblem | None:
    """Why one setting may not become *value* under the applied profile. None when it may.

    An id that is not declared, a value outside its type or floor, and a value
    looser than the profile sets are refused. A setting the profile names may
    only become stricter than the profile's own value: a number with a maximum
    may go down, a ranked choice may go up, and anything else stays as it is.
    """
    try:
        entry = registries.get(RegistryKind.SETTINGS, key)
    except KeyError:
        return _unknown(key)
    refusal = setting_refusal(registries, key, value)
    if refusal is not None:
        return refusal
    if isinstance(value, int) and value < 0:
        # A reader of a whole number takes a negative one as not set, which
        # would loosen the limit the setting stands for.
        return _beyond(key)
    profile = profiles.get(profile_id)
    chain = _broken(profile_id) if profile is None else _chain(profile, profiles)
    if isinstance(chain, ProfileProblem):
        return chain
    pinned = _merged(chain)[2]
    if key not in pinned:
        return None
    set_by_profile = pinned[key]
    ranked = _STRICTNESS.get(key)
    if ranked is not None:
        kept = set_by_profile in ranked and ranked.index(value) >= ranked.index(set_by_profile)
    elif isinstance(set_by_profile, int) and not isinstance(set_by_profile, bool):
        lowers = getattr(entry.value, "maximum", None) is not None
        kept = value == set_by_profile or (lowers and value <= set_by_profile)
    else:
        kept = value == set_by_profile
    if kept:
        return None
    return _problem("profile_limit", _say(
        f"The profile {profile_id} sets '{key}'. It can be made stricter, not looser.",
        f"الملف {profile_id} يضبط '{key}'. يجوز تشديده لا تخفيفه."))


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


def _table_ids(registries: Registries) -> set[str]:
    """Options whose anchor is a table. A table is not a choice."""
    found: set[str] = set()
    for entry in registries.entries:
        anchor = str(getattr(entry.value, "anchor", ""))
        if entry.kind is RegistryKind.OPTIONS and anchor.startswith("table:"):
            found.add(entry.id)
    return found


def _table(entry_id: str) -> ProfileProblem:
    return _problem("table_off", _say(
        f"A table is not a choice: '{entry_id}'.",
        f"الجدول ليس خيارا: '{entry_id}'."))


def table_choice_problems(option_ids: Sequence[str], registries: Registries) -> tuple[ProfileProblem, ...]:
    """Floors are already refused. A table option is the same kind of choice."""
    tables = _table_ids(registries)
    return tuple(_table(option_id) for option_id in option_ids if option_id in tables)


def network_option_problems(
    present: set[str], option_ids: Sequence[str], registries: Registries,
) -> tuple[ProfileProblem, ...]:
    """A network the profile uses is on only when its network option is on."""
    on = set(option_ids)
    found: list[ProfileProblem] = []
    for entry in registries.entries:
        if entry.kind is not RegistryKind.NETWORKS or entry.module not in present:
            continue
        if entry.id in on:
            continue
        found.append(_problem("network_option", _say(
            f"A profile that uses a network must turn '{entry.id}' on.",
            f"ملف تعريف يستخدم شبكة يجب أن يشغّل '{entry.id}'.")))
    return tuple(found)


def unbound_action_problems(
    option_ids: Sequence[str], modules: Sequence[ModuleInfo], registries: Registries,
) -> tuple[ProfileProblem, ...]:
    """An outward network action the profile turns on must be bound."""
    from kazsocial.kernel.registry import unbound_action_sentences

    found: list[ProfileProblem] = []
    for sentence in unbound_action_sentences(option_ids, modules, registries):
        option_id = sentence.split("'")[1]
        found.append(_problem("unbound_action", _say(
            sentence, f"إجراء بلا ربط: '{option_id}'.")))
    return tuple(found)


def platform_terms_problems(
    notices: Sequence[Notice], present: set[str], registries: Registries,
) -> tuple[ProfileProblem, ...]:
    """A network profile records the platform terms in both languages, with a source."""
    uses = any(
        entry.kind is RegistryKind.NETWORKS and entry.module in present
        for entry in registries.entries
    )
    if not uses:
        return ()
    from kazsocial.kernel.registry import terms_notice_ready

    if terms_notice_ready(notices):
        return ()
    return (_problem("platform_terms", _say(
        "A profile that turns a network on must record the platform terms.",
        "ملف تعريف يشغّل شبكة يجب أن يسجّل شروط المنصة.")),)


def network_action_problems(
    module_ids: Sequence[str],
    option_ids: Sequence[str],
    registries: Registries,
) -> tuple[ProfileProblem, ...]:
    """A profile that turns a network on must turn on at least one action."""
    if not _names_network(module_ids, option_ids):
        return ()
    if any(_is_action(registries, option_id) for option_id in option_ids):
        return ()
    return (_problem("network_action", _say(
        "A profile that turns a network on must enable an action.",
        "ملف تعريف يشغّل شبكة يجب أن يشغّل إجراء.")),)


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
    *,
    addition: bool = False,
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
    found.extend(table_choice_problems([*on, *off], registries))
    # An addition restores what a removal turned off, so its option list alone
    # does not describe what it enables. A profile that is applied does.
    if not addition:
        found.extend(network_action_problems(named, on, registries))
        found.extend(network_option_problems(present, on, registries))
        found.extend(unbound_action_problems(on, tuple(modules), registries))
        found.extend(platform_terms_problems(notices, present, registries))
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
        tuple(notices) + _unwired_notices(on, registries),
        tuple(inputs),
    )
    return (), resolved


def _unwired_notices(option_ids: Sequence[str], registries: Registries) -> tuple[Notice, ...]:
    """A stub the profile turns on is named. It is not a refusal."""
    from kazsocial.kernel.registry import unwired_option_notices

    return tuple(
        Notice(Bilingual(str(item), item.ar), "", item.code)
        for item in unwired_option_notices(option_ids, registries)
    )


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


def _setting_changed(key: str) -> ProfileProblem:
    return _problem("setting_changed", _say(
        f"The organisation already set {key}. Leave it out of this addition, "
        "or apply one profile with reset true to start over.",
        f"الجهة ضبطت {key} مسبقا. اتركه خارج هذه الإضافة، "
        "أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد."))


def _with_supplied(
    resolved: Resolved, registries: Registries, supplied: Mapping[str, object] | None,
) -> Resolved:
    """Refuse a missing or extra input, then merge the supplied values."""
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
        return replace(resolved, settings=tuple(sorted(merged.items())))
    return resolved


_ADD_NEXT = {
    "held": (
        "Do not turn it on in this addition.",
        "لا تشغله في هذه الإضافة.",
    ),
    "floor_off": (
        "Leave the floor out of this addition.",
        "اترك القاعدة خارج هذه الإضافة.",
    ),
    "beyond_floor": (
        "Use a value inside the floor, or leave the key out.",
        "استخدم قيمة داخل القاعدة، أو اترك المفتاح.",
    ),
    "bad_type": (
        "Use a value of the declared type, or leave the key out.",
        "استخدم قيمة من النوع المعلن، أو اترك المفتاح.",
    ),
    "outside_model": (
        "Leave the outside model out of this addition.",
        "اترك النموذج الخارجي خارج هذه الإضافة.",
    ),
    "missing_module": (
        "Install the module before adding it.",
        "ثبّت الوحدة قبل إضافتها.",
    ),
    "network_governor": (
        "Set both, or add the network only where the organisation has already set both.",
        "اضبطهما، أو أضف الشبكة حيث ضبطتهما الجهة مسبقا.",
    ),
    "missing_input": (
        "Supply the input before adding the module.",
        "قدّم المدخل قبل إضافة الوحدة.",
    ),
}


def _for_addition(problem: ProfileProblem) -> ProfileProblem:
    """The same refusal, plus what to do. Nothing has been written."""
    extra = _ADD_NEXT.get(problem.code)
    if extra is None:
        return problem
    return _problem(problem.code, _say(
        f"{problem.message.en} {extra[0]}",
        f"{problem.message.ar} {extra[1]}",
    ))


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
    with reset true. Reset replaces every module and option choice. To add a
    module without replacing those choices, call ``add_module``.
    ``supplied`` fills the inputs the profile declares. A missing one refuses.
    """
    found, resolved = examine(profile, profiles, modules, registries)
    if found or resolved is None:
        raise ProfileRefused(found[0])
    resolved = _with_supplied(resolved, registries, supplied)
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
        f"select kazsocial_apply_profile('{tenant_id}', '{resolved.id}', "
        f"'{resolved.version}', {modules}, {turned_on}, {turned_off}, "
        f"{settings}, {flag}, {present});"
    )


def _shipped_profile_ids(module_id: str, modules: Sequence[ModuleInfo]) -> tuple[str, ...]:
    """Profile ids *module_id* declares. Empty when it declares none."""
    for module in modules:
        if module.id != module_id:
            continue
        items, read_problems = declarations(module)
        if read_problems:
            raise ProfileRefused(_problem("unknown_key", _say(
                read_problems[0], "تعذّرت قراءة تصريحات الوحدة.")))
        return tuple(item.id for kind, item in items if kind is RegistryKind.PROFILES)
    return ()


def _not_own(profile_id: str, module_id: str) -> ProfileProblem:
    return _problem("not_own_profile", _say(
        f"Profile '{profile_id}' is not a profile of module '{module_id}'. "
        "Use the profile that module ships.",
        f"الملف '{profile_id}' ليس ملفا للوحدة '{module_id}'. "
        "استخدم الملف الذي تشحنه الوحدة.",
    ))


def _name_profile(module_id: str) -> ProfileProblem:
    return _problem("not_own_profile", _say(
        f"Module '{module_id}' ships more than one profile. Name the profile.",
        f"الوحدة '{module_id}' تشحن أكثر من ملف. سمّ الملف.",
    ))


def _own_profile(
    module_id: str,
    profile_id: str | None,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
) -> Profile | None:
    """The profile this module ships. Another module's profile is refused.

    A module that ships one loaded profile is added with that profile.
    A module that ships more than one requires *profile_id*. A module that
    ships none is added without one: the database refuses a named profile
    that the module does not ship, so it is refused here first.
    """
    shipped = _shipped_profile_ids(module_id, modules)
    if profile_id:
        if profile_id not in shipped:
            raise ProfileRefused(_not_own(profile_id, module_id))
        found = profiles.get(profile_id)
        if found is None:
            raise ProfileRefused(_unknown(profile_id))
        return found
    owned = [profiles[item] for item in shipped if item in profiles]
    if len(owned) > 1:
        raise ProfileRefused(_name_profile(module_id))
    if len(owned) == 1:
        return owned[0]
    if shipped:
        raise ProfileRefused(_not_own(shipped[0], module_id))
    return None


def _addition_shape(
    module_id: str,
    source: Profile | None,
    profiles: Mapping[str, Profile],
    options_on: Sequence[str] | None,
    settings: Mapping[str, object] | None,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], dict[str, object], tuple[str, ...]]:
    """Modules, options on, options off, settings and inputs for one addition.

    The chain is the one ``apply_profile`` resolves. The module is not appended
    to a profile that does not name it. Caller-selected options do not drop
    the inputs that chain requires.
    """
    if source is None:
        return (module_id,), tuple(options_on or ()), (), dict(settings or {}), ()
    chain = _chain(source, profiles)
    if isinstance(chain, ProfileProblem):
        raise ProfileRefused(chain)
    named, options, merged_settings, _notices, inputs = _merged(chain)
    if module_id not in named:
        raise ProfileRefused(_not_own(source.id, module_id))
    if options_on is None:
        chosen = [option_id for option_id, enabled in options.items() if enabled]
    else:
        chosen = list(options_on)
    turned_off = [option_id for option_id, enabled in options.items() if not enabled]
    proposal = dict(settings) if settings is not None else dict(merged_settings)
    return tuple(named), tuple(chosen), tuple(turned_off), proposal, tuple(inputs)


def _read_settings(tenant_id: str, query: Callable[[str], str]) -> dict[str, object]:
    """The organisation's settings, from ``kazsocial_tenant_settings_json``."""
    _tenant(tenant_id)
    raw = query(f"select kazsocial_tenant_settings_json('{tenant_id}'::uuid)::text").strip()
    if raw in ("", "null"):
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProfileRefused(_problem("unknown_key", _say(
            "The organisation's settings could not be read.",
            "تعذّرت قراءة إعدادات الجهة."))) from exc
    if not isinstance(parsed, list):
        raise ProfileRefused(_problem("unknown_key", _say(
            "The organisation's settings could not be read.",
            "تعذّرت قراءة إعدادات الجهة.")))
    found: dict[str, object] = {}
    for item in parsed:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            raise ProfileRefused(_problem("unknown_key", _say(
                "The organisation's settings could not be read.",
                "تعذّرت قراءة إعدادات الجهة.")))
        found[item["key"]] = item.get("value")
    return found


def _read_option_choices(
    tenant_id: str, query: Callable[[str], str],
) -> dict[str, tuple[bool, str | None, str | None]]:
    """Stored option rows: enabled, off_cause, removed_with.

    The text comes from ``kazsocial_tenant_option_choices_json``. A caller map
    is not an origin.
    """
    _tenant(tenant_id)
    raw = query(
        f"select kazsocial_tenant_option_choices_json('{tenant_id}'::uuid)::text"
    ).strip()
    if raw in ("", "null"):
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProfileRefused(_unreadable_choices()) from exc
    if not isinstance(parsed, list):
        raise ProfileRefused(_unreadable_choices())
    found: dict[str, tuple[bool, str | None, str | None]] = {}
    for item in parsed:
        if not isinstance(item, dict) or not isinstance(item.get("option_id"), str):
            raise ProfileRefused(_unreadable_choices())
        enabled = item.get("enabled")
        cause = item.get("off_cause")
        removed = item.get("removed_with")
        if not isinstance(enabled, bool):
            raise ProfileRefused(_unreadable_choices())
        if cause is not None and not isinstance(cause, str):
            raise ProfileRefused(_unreadable_choices())
        if removed is not None and not isinstance(removed, str):
            raise ProfileRefused(_unreadable_choices())
        found[item["option_id"]] = (enabled, cause, removed)
    return found


def _unreadable_choices() -> ProfileProblem:
    return _problem("unreadable_choices", _say(
        "The organisation's option choices could not be read.",
        "تعذّرت قراءة خيارات الجهة.",
    ))


def _effective_options(
    resolved: Resolved,
    origins: Mapping[str, tuple[bool, str | None, str | None]],
    owned: Collection[str],
) -> Resolved:
    """The state the write leaves, from the rows read before it.

    Organisation and unresolved offs stay off. A removal off of a module in
    this addition comes back on. An option of those modules that is already
    on stays in the result, including one the profile itself does not name.
    """
    stay_off = {
        option_id
        for option_id, (enabled, cause, _removed) in origins.items()
        if not enabled and cause in {"organisation", "unresolved"}
    }
    modules = set(resolved.modules)
    restored = {
        option_id
        for option_id, (enabled, cause, removed) in origins.items()
        if not enabled and cause == "removal" and removed in modules
    }
    already_on = {
        option_id
        for option_id, (enabled, _cause, _removed) in origins.items()
        if enabled and option_id in owned
    }
    unresolved = tuple(sorted(
        option_id
        for option_id, (enabled, cause, removed) in origins.items()
        if not enabled and cause == "unresolved" and removed in modules
    ))
    stored = tuple(sorted(
        (set(resolved.stored_options) - stay_off) | restored | already_on
    ))
    turned_on = tuple(sorted(
        (set(resolved.options_on) - stay_off) | restored | already_on
    ))
    return replace(
        resolved, stored_options=stored, options_on=turned_on, unresolved=unresolved,
    )


def add_module(
    module_id: str,
    profiles: Mapping[str, Profile],
    modules: Sequence[ModuleInfo],
    registries: Registries,
    tenant_id: str,
    write: Callable[[str], object],
    *,
    query: Callable[[str], str],
    profile_id: str | None = None,
    options_on: Sequence[str] | None = None,
    settings: Mapping[str, object] | None = None,
    supplied: Mapping[str, object] | None = None,
    existing_modules: Mapping[str, bool] | None = None,
    existing_options: Mapping[str, bool] | None = None,
) -> Resolved:
    """Turn one module on for an organisation that already has a profile.

    The profile is one this module ships. Another module's profile is refused.
    Inheritance is resolved as ``apply_profile`` resolves it, so a parent input
    stays required. Options come from that profile, or from *options_on* when
    the caller passes them. Passing options does not drop a required input.
    *query* runs ``kazsocial_tenant_settings_json`` and
    ``kazsocial_tenant_option_choices_json`` and returns each text. A profile
    value for a key the organisation already set is not written. A value
    passed in *settings* that differs refuses the whole addition. The same
    call again writes nothing and does not raise. A module ``remove_module``
    turned off comes back, with the options that removal turned off. An
    option the organisation turned off stays off. An option an upgrade could
    not classify stays off, and ``unresolved`` on the return names it. A
    deliberate choice turns that one option on. When *write* returns the
    text of ``kazsocial_add_module``, that text is the committed state and it
    replaces the proposal: options already on, options this call turns on,
    options restored from a removal, options the organisation turned off,
    and unresolved options.

    The checks are ``examine`` and ``setting_refusal``. A refusal writes nothing.
    The database reads the settings again and is the authority.
    """
    if not _SAFE.fullmatch(module_id):
        raise ProfileRefused(_unknown(module_id))
    stored = _read_settings(tenant_id, query)
    source = _own_profile(module_id, profile_id, profiles, modules)
    named, chosen, turned_off, proposal, inputs = _addition_shape(
        module_id, source, profiles, options_on, settings)
    if settings is None:
        proposal = {key: value for key, value in proposal.items() if key not in stored}
    else:
        for key, value in proposal.items():
            if key in stored and stored[key] != value:
                raise ProfileRefused(_setting_changed(key))
    if existing_modules is not None:
        for item in named:
            if existing_modules.get(item) is False:
                raise ProfileRefused(_problem("choice_kept", _say(
                    f"The organisation turned module {item} off. This addition does not "
                    "turn it on. Apply one profile with reset true to start over.",
                    f"الجهة أوقفت الوحدة {item}. هذه الإضافة لا تشغلها. "
                    "طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.")))
    origins = _read_option_choices(tenant_id, query)
    if existing_options is not None:
        named_ids = set(named)
        for item in chosen:
            if existing_options.get(item) is not False:
                continue
            row = origins.get(item)
            if row is not None and (
                (not row[0] and row[1] in {"organisation", "unresolved"})
                or (row[1] == "removal" and row[2] in named_ids)
            ):
                continue
            raise ProfileRefused(_problem("choice_kept", _say(
                f"The organisation turned {item} off. This addition does not turn it on. "
                "Apply one profile with reset true to start over.",
                f"الجهة أوقفت {item}. هذه الإضافة لا تشغله. "
                "طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.")))
        for item in turned_off:
            if existing_options.get(item) is True:
                raise ProfileRefused(_problem("choice_kept", _say(
                    f"This addition would turn off {item}. Leave it out, or apply one "
                    "profile with reset true to start over.",
                    f"هذه الإضافة ستوقف {item}. اتركه، أو طبّق ملفا واحدا مع "
                    "reset بقيمة true للبدء من جديد.")))
    examine_settings = dict(proposal)
    filled: set[str] = set()
    if _names_network(named, chosen):
        for key in _GOVERNOR_SETTINGS:
            if key not in examine_settings and key in stored:
                examine_settings[key] = stored[key]
                filled.add(key)
    addition = Profile(
        "addition", _say("Addition", "إضافة"), "1", "",
        named, chosen, turned_off, tuple(sorted(examine_settings.items())), (), inputs,
    )
    found, resolved = examine(addition, {}, modules, registries, addition=True)
    if found or resolved is None:
        raise ProfileRefused(_for_addition(found[0]))
    try:
        resolved = _with_supplied(resolved, registries, supplied)
    except ProfileRefused as refused:
        raise ProfileRefused(_for_addition(refused.problem)) from refused
    written = tuple((key, value) for key, value in resolved.settings if key not in filled)
    resolved = replace(resolved, settings=written)
    present = set(resolved.modules)
    owned = {
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.OPTIONS and entry.module in present
    }
    resolved = _effective_options(resolved, origins, owned)
    reported = write(_addition_sql(
        resolved, module_id, tenant_id, modules, inputs,
        None if source is None else source.id,
    ))
    committed = _parse_committed(reported)
    if committed is not None:
        resolved = _with_committed(resolved, committed, registries)
    return resolved


def _parse_committed(reported: object) -> dict[str, object] | None:
    """The jsonb ``kazsocial_add_module`` returns, or None when *write* did not run it."""
    if not isinstance(reported, str):
        return None
    start = reported.find("{")
    if start < 0:
        return None
    try:
        parsed = json.loads(reported[start:])
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    modules = parsed.get("modules")
    options = parsed.get("options")
    if not isinstance(modules, list) or not isinstance(options, list):
        return None
    return parsed


def _with_committed(
    resolved: Resolved, payload: dict[str, object], registries: Registries,
) -> Resolved:
    """Replace the proposal with the rows the locked write left."""
    modules = tuple(sorted(
        item["module_id"]
        for item in payload["modules"]  # type: ignore[union-attr]
        if isinstance(item, dict) and item.get("enabled") is True
        and isinstance(item.get("module_id"), str)
    ))
    enabled: list[str] = []
    unresolved: list[str] = []
    organisation_off: list[str] = []
    for item in payload["options"]:  # type: ignore[union-attr]
        if not isinstance(item, dict) or not isinstance(item.get("option_id"), str):
            continue
        option_id = item["option_id"]
        if item.get("enabled") is True:
            enabled.append(option_id)
            continue
        if item.get("off_cause") == "unresolved":
            unresolved.append(option_id)
        elif item.get("off_cause") == "organisation":
            organisation_off.append(option_id)
    present = set(modules)
    floors = [
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.FLOORS and entry.module in present
    ]
    stored = tuple(sorted(enabled))
    return replace(
        resolved,
        modules=modules,
        stored_options=stored,
        options_on=tuple(sorted(set(stored) | set(floors))),
        options_off=tuple(sorted(organisation_off)),
        unresolved=tuple(sorted(unresolved)),
    )


def _addition_sql(
    resolved: Resolved,
    module_id: str,
    tenant_id: str,
    installed: Sequence[ModuleInfo],
    inputs: Sequence[str],
    profile_id: str | None,
) -> str:
    """The statement that inserts *resolved* beside the choices already stored."""
    if not _UUID.fullmatch(tenant_id):
        raise ProfileRefused(_problem("unknown_id", _say(
            "The organisation id is not valid.", "معرّف الجهة غير صالح.")))
    if not _SAFE.fullmatch(module_id):
        raise ProfileRefused(_unknown(module_id))
    if profile_id is not None and not _SAFE.fullmatch(profile_id):
        raise ProfileRefused(_unknown(profile_id))
    named = "null" if profile_id is None else f"'{profile_id}'"
    present = _installed_json(installed)
    return (
        f"select kazsocial_add_module('{tenant_id}', '{module_id}', "
        f"{_sql_list(resolved.modules)}, {_sql_list(resolved.stored_options)}, "
        f"{_sql_list(resolved.options_off)}, {_sql_settings(resolved.settings)}, "
        f"{_sql_list(inputs)}, {present}, {named});"
    )


def remove_module(
    module_id: str,
    modules: Sequence[ModuleInfo],
    registries: Registries,
    tenant_id: str,
    write: Callable[[str], None],
    *,
    enabled_ids: Collection[str] | None = None,
) -> None:
    """Turn one module off. Its options that were on go off. Its rows stay.

    The database sets ``kept_floors`` and marks those options ``removal``.
    An option that was already off stays the organisation's choice.
    A module that another enabled module requires is refused, and nothing changes.
    """
    _tenant(tenant_id)
    if not _SAFE.fullmatch(module_id):
        raise ProfileRefused(_unknown(module_id))
    if module_id not in {module.id for module in modules}:
        raise ProfileRefused(_for_addition(_missing(module_id)))
    if enabled_ids is not None:
        problem = _required_problem(modules, enabled_ids, module_id, False)
        if problem is not None:
            raise ProfileRefused(problem)
    floors = _floor_ids(registries)
    option_ids = tuple(sorted(
        entry.id for entry in registries.entries
        if entry.kind is RegistryKind.OPTIONS and entry.module == module_id and entry.id not in floors
    ))
    write(
        "select kazsocial_remove_module("
        f"'{tenant_id}', '{module_id}', {_sql_list(option_ids)}, {_installed_json(modules)});"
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
    if enabled:
        cause, removed = "null", "null"
    else:
        cause, removed = "'organisation'", "null"
    return _choice_lock(tenant_id) + (
        "insert into profile_options "
        "(id, tenant_id, option_id, enabled, off_cause, removed_with) "
        f"values (gen_random_uuid(), '{tenant_id}', '{option_id}', {flag}, "
        f"{cause}, {removed}) "
        "on conflict (tenant_id, option_id) do update set "
        "enabled = excluded.enabled, off_cause = excluded.off_cause, "
        "removed_with = excluded.removed_with;"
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
    if enabled:
        assignment = "enabled = true, kept_floors = false"
    else:
        assignment = "enabled = false, kept_floors = false"
    return _choice_lock(tenant_id) + (
        f"update profile_modules set {assignment} "
        f"where tenant_id = '{tenant_id}' and module_id = '{module_id}';"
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
    return _choice_lock(tenant_id) + (
        "insert into tenant_settings (id, tenant_id, key, value) "
        f"values (gen_random_uuid(), '{tenant_id}', '{key}', {literal}) "
        "on conflict (tenant_id, key) do update set value = excluded.value;"
    )


def _choice_lock(tenant_id: str) -> str:
    """The same lock add, remove and apply take, before this choice writes."""
    return f"select kazsocial_profile_lock('{tenant_id}'); "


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
    from kazsocial.kernel import loader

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
        "when (select digest from profile_rule_installs) is distinct from kazsocial_rules_digest() "
        "then 'stale' "
        "when (select modules from profile_rule_installs) is distinct from "
        f"kazsocial_rules_modules({expected}) then 'stale' "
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
    include the ``kazsocial.modules`` entry points. A failed statement or a row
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
    includes the ``kazsocial.modules`` entry points, and the next call inserts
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
    bounds: list[tuple[str, int | None, int | None, str, tuple[str, ...]]] = []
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
            value_type = "integer" if minimum is not None or maximum is not None else "token"
        raw_choices = getattr(entry.value, "choices", ()) or ()
        choices = tuple(sorted(item for item in raw_choices if isinstance(item, str)))
        bounds.append((entry.id, minimum, maximum, value_type, choices))
    public = [
        (entry.id, entry.module)
        for entry in registries.entries
        if entry.kind is RegistryKind.PUBLIC_ACTIONS
    ]
    private = [
        (entry.id, entry.module)
        for entry in registries.entries
        if entry.kind is RegistryKind.PRIVATE_ACTIONS
    ]
    return _rules_sql(
        locks, edges, bounds, public, private, modules, _catalog_rows(registries, modules),
    )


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


def _catalog_rows(
    registries: Registries, modules: Sequence[ModuleInfo],
) -> tuple[tuple[str, str, str, str], ...]:
    """Option, network, profile, member and required-input rows the database checks.

    A member row names a module the profile itself lists. The database computes
    the rest of the closure from ``profile_module_requires``.
    """
    rows: set[tuple[str, str, str, str]] = set()
    for entry in registries.entries:
        if entry.kind is RegistryKind.OPTIONS:
            rows.add((entry.module, "option", entry.id, ""))
        elif entry.kind is RegistryKind.NETWORKS:
            rows.add((entry.module, "network", entry.id, ""))
    loaded = load_registered(modules)
    for module in modules:
        for profile_id in _shipped_profile_ids(module.id, modules):
            if profile_id not in loaded:
                continue
            rows.add((module.id, "profile", profile_id, profile_id))
            chain = _chain(loaded[profile_id], loaded)
            if isinstance(chain, ProfileProblem):
                raise ProfileRefused(chain)
            named, _options, _settings, _notices, inputs = _merged(chain)
            for key in inputs:
                rows.add((module.id, "input", key, profile_id))
            for member in named:
                rows.add((module.id, "member", member, profile_id))
    return tuple(sorted(rows))


def _catalog_json(rows: Sequence[tuple[str, str, str, str]]) -> str:
    items = []
    for module_id, kind, entry_id, profile_id in rows:
        profile = '""' if profile_id == "" else _json_text(profile_id)
        items.append(
            "{" + _json_text("module_id") + ":" + _json_text(module_id)
            + "," + _json_text("kind") + ":" + _json_text(kind)
            + "," + _json_text("entry_id") + ":" + _json_text(entry_id)
            + "," + _json_text("profile_id") + ":" + profile + "}"
        )
    return _json_array(items)


def _action_items(pairs: Sequence[tuple[str, str]], visibility: str) -> list[str]:
    seen: set[str] = set()
    items = []
    for action_id, module_id in sorted(pairs):
        if action_id in seen:
            continue
        seen.add(action_id)
        items.append(
            "{" + _json_text("action_id") + ":" + _json_text(action_id)
            + "," + _json_text("module_id") + ":" + _json_text(module_id)
            + "," + _json_text("visibility") + ":" + _json_text(visibility) + "}"
        )
    return items


def _rules_sql(
    locks: Sequence[tuple[str, str, str]],
    edges: Sequence[tuple[str, str]],
    bounds: Sequence[tuple[str, int | None, int | None, str, tuple[str, ...]]],
    public: Sequence[tuple[str, str]],
    private: Sequence[tuple[str, str]],
    modules: Sequence[ModuleInfo],
    catalog: Sequence[tuple[str, str, str, str]],
) -> str:
    """One statement. The database replaces the rule sets together or nothing."""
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
    for key, minimum, maximum, value_type, choices in sorted(bounds, key=lambda item: item[0]):
        low = "null" if minimum is None else str(minimum)
        high = "null" if maximum is None else str(maximum)
        listed = "[" + ",".join(_json_text(item) for item in choices) + "]"
        bound_items.append(
            "{" + _json_text("key") + ":" + _json_text(key)
            + "," + _json_text("minimum") + ":" + low
            + "," + _json_text("maximum") + ":" + high
            + "," + _json_text("value_type") + ":" + _json_text(value_type)
            + "," + _json_text("choices") + ":" + listed + "}"
        )
    public_items = _action_items(public, "public") + _action_items(private, "private")
    return (
        "select kazsocial_install_rules("
        + _json_array(lock_items) + ", "
        + _json_array(edge_items) + ", "
        + _json_array(bound_items) + ", "
        + _json_array(public_items) + ", "
        + _installed_json(modules) + ", "
        + _catalog_json(catalog) + ");\n"
    )
