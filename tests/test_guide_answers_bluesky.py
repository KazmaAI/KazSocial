"""The developer guide's answers to the Bluesky builder are true.

Each test runs the code an answer depends on, then ties the answer to the
section of both guides that gives it. Items are those of
``examples/bluesky/STUCK.md``. No database and no network.
"""

from __future__ import annotations

import asyncio
import importlib
import inspect
import re
import subprocess
import sys
from dataclasses import fields
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial.modules.profiles.ports import ProfileRefused

ROOT = Path(__file__).resolve().parents[1]
NAME = "brine"
PACKAGE = f"kazsocial_{NAME}_network"

_GUIDES = {
    "en": ROOT / "docs" / "10-developer-guide.md",
    "ar": ROOT / "docs" / "10-developer-guide.ar.md",
}
_HEADINGS = {
    "en": {
        "settings": "### Options, settings, and ports",
        "adapter": "### The adapter, the secret, and HTTP",
        "migrations": "### Migrations, deletions, and private kinds",
        "journal": "### The effect journal, the permit, and the governor",
        "on": "### Turning the module on",
        "answers": "### The answers a builder needs",
    },
    "ar": {
        "settings": "### الخيارات والإعدادات والمنافذ",
        "adapter": "### المحوّل والسر وHTTP",
        "migrations": "### الترحيلات والحذف والأنواع الخاصة",
        "journal": "### دفتر الأثر والإذن والحاكم",
        "on": "### تشغيل الوحدة",
        "answers": "### أجوبة يحتاجها الباني",
    },
}


def _section(language: str, key: str) -> str:
    text = _GUIDES[language].read_text(encoding="utf-8")
    heading = _HEADINGS[language][key] + "\n"
    assert heading in text, (language, key)
    body = text.split(heading, 1)[1]
    return re.split(r"(?m)^##+ ", body)[0]


def _guides_say(key: str, *tokens: str) -> None:
    """Every token, taken from the code, is in that section of both guides."""
    for language in _GUIDES:
        body = " ".join(_section(language, key).split())
        for token in tokens:
            assert token in body, (language, key, token)


def _copy(dest: Path, name: str) -> Path:
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), "network", name,
         "--title-ar", "نهر", "--into", str(dest)],
        capture_output=True, check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return dest


def _load(dest: Path, name: str):
    from kazsocial.kernel.loader import find_builtin, find_plugins

    package = f"kazsocial_{name}_network"
    sys.path.insert(0, str(dest))
    importlib.invalidate_caches()
    entry = SimpleNamespace(name=f"{name}.network", value=package)
    found = find_plugins([entry])
    return found[0], tuple(find_builtin()) + found


def _unload(dest: Path, name: str) -> None:
    package = f"kazsocial_{name}_network"
    if str(dest) in sys.path:
        sys.path.remove(str(dest))
    for key in list(sys.modules):
        if key == package or key.startswith(package + "."):
            del sys.modules[key]


@pytest.fixture(scope="module")
def starter(tmp_path_factory):
    """One copied network starter, shared by the tests that do not edit it."""
    dest = _copy(tmp_path_factory.mktemp("starter") / "module", NAME)
    module, installed = _load(dest, NAME)
    adapter = importlib.import_module(f"{PACKAGE}.adapters.network")
    yield SimpleNamespace(
        dest=dest, module=module, installed=installed,
        adapter=adapter.BrineNetwork,
        kinds=importlib.import_module(f"{PACKAGE}.kinds"),
        settings=importlib.import_module(f"{PACKAGE}.settings"),
    )
    _unload(dest, NAME)


def _check(starter) -> list[str]:
    from kazsocial.testing.network import problems

    return problems(starter.module, starter.installed)


def _raises(option_id: str):
    async def method(self, *args, **kwargs):
        del self, args, kwargs
        raise NotWired(option_id)

    return method


def _returns(value):
    async def method(self, *args, **kwargs):
        del self, args, kwargs
        return value

    return method


def _like(original, replacement):
    """*replacement* with the signature of *original*, which the check reads."""
    replacement.__signature__ = inspect.signature(original)
    return replacement


# -- Bluesky 1: floors, check and capabilities answer ---------------------


def test_floors_check_and_capabilities_answer_and_raising_is_refused(
    starter, monkeypatch,
) -> None:
    from kazsocial.modules.conversations.ports import (
        FloorVerdict, NetworkCapabilities, NetworkFloor,
    )

    assert _check(starter) == []
    adapter = starter.adapter()
    ids = [item.id for item in starter.kinds.FLOORS]
    assert [f.id for f in asyncio.run(adapter.floors(None))] == ids
    assert [v.floor_id for v in asyncio.run(adapter.check(None, None))] == ids

    for name in ("floors", "check", "capabilities"):
        with monkeypatch.context() as patch:
            original = getattr(starter.adapter, name)
            patch.setattr(starter.adapter, name, _like(original, _raises(adapter.option_id)))
            found = _check(starter)
            assert any(f".{name}: a pure method raised NotWired" in p for p in found), found

    # A verdict for a floor nobody declared, and none for the declared one.
    with monkeypatch.context() as patch:
        wrong = _returns((FloorVerdict(f"{NAME}.floor.other", True),))
        patch.setattr(starter.adapter, "check", _like(starter.adapter.check, wrong))
        assert any(".check" in p for p in _check(starter))

    _guides_say(
        "journal", "`FLOORS`", f"`{NetworkFloor.__name__}`", f"`{FloorVerdict.__name__}`",
        f"`{NotWired.__name__}`", "`floors`", "`check`", "`capabilities`",
    )
    assert NetworkCapabilities.__name__ in _GUIDES["en"].read_text(encoding="utf-8")


# -- Bluesky 2: the verdict class and the shape of ``proposed`` -----------


def _listed_fields(language: str, cls: type) -> list[str]:
    """The names in the guide's "`Class` fields: a, b, c." sentence."""
    lead = {"en": rf"`{cls.__name__}` fields:", "ar": rf"حقول `{cls.__name__}`:"}[language]
    found = re.search(lead + r"([^.]*)\.", _section(language, "settings"))
    assert found, (language, cls.__name__)
    return re.findall(r"[a-z][a-z_]*", found.group(1))


def test_a_floor_gets_a_proposed_action_and_answers_with_verdicts(starter) -> None:
    from kazsocial.kernel.registry import build_registries
    from kazsocial.modules.conversations.ports import FloorVerdict, ProposedAction
    from kazsocial.modules.governor.services.decide import Governor

    for cls in (FloorVerdict, ProposedAction):
        names = [item.name for item in fields(cls)]
        for language in _GUIDES:
            assert _listed_fields(language, cls) == names, (language, cls.__name__)

    network = starter.adapter()
    seen: list[object] = []

    class Spy:
        def __init__(self, answer) -> None:
            self.answer = answer

        async def check(self, ctx, proposed):
            seen.append(proposed)
            if self.answer is None:
                raise NotWired(network.option_id)
            return self.answer

    class People:
        async def get_account(self, ctx, account_id):
            return SimpleNamespace(network=network.option_id)

    governor = Governor.__new__(Governor)
    governor._people = People()
    governor._registries = build_registries(starter.installed)
    proposed = ProposedAction(f"{NAME}.publish", uuid4(), text="made up")

    def decide(answer):
        spy = Spy(answer)
        governor._network_for = lambda network_id: spy
        return asyncio.run(governor.check_network_floors(None, proposed))

    ids = [item.id for item in starter.kinds.FLOORS]
    assert decide(tuple(FloorVerdict(i, True) for i in ids)) is None
    assert seen[-1] is proposed
    refused = decide(tuple(FloorVerdict(i, False) for i in ids))
    assert refused is not None and refused.floor_ids == (ids[0],)
    # An empty answer is not enough while FLOORS is not empty, and a raise denies.
    assert decide(()) is not None
    assert decide(None) is not None


# -- Bluesky 3: where the intake is recorded ------------------------------


def test_the_intake_word_is_in_kinds_and_in_capabilities(starter, monkeypatch) -> None:
    from kazsocial.testing.network import _INTAKE

    intake = starter.kinds.INTAKE
    caps = asyncio.run(starter.adapter().capabilities(None, None))
    assert intake in _INTAKE and caps.extras["intake"] == intake
    assert _check(starter) == []

    with monkeypatch.context() as patch:
        patch.setattr(starter.kinds, "INTAKE", "push")
        assert any("intake must be polling, stream, or webhook" in p for p in _check(starter))
    with monkeypatch.context() as patch:
        other = "webhook" if intake != "webhook" else "polling"
        patch.setattr(starter.kinds, "INTAKE", other)
        assert any("capabilities intake does not match INTAKE" in p for p in _check(starter))

    # The sample header is absent, blank, or present and unproved: all false.
    verify = starter.adapter().verify_webhook
    for headers in ({}, {"x-place-secret": " "}, {"x-place-secret": "made-up"}):
        assert asyncio.run(verify(headers, b"{}")) is False

    _guides_say(
        "adapter", "`INTAKE`", "`kinds.py`", "`extras`", "`intake`", "`verify_webhook`",
        *(f"`{word}`" for word in sorted(_INTAKE)),
    )
    _guides_say("answers", "`x-place-secret`")


# -- Bluesky 4: reconcile raises until wired ------------------------------


def test_reconcile_raises_until_wired_and_then_returns_an_effect_result(
    starter, monkeypatch,
) -> None:
    from kazsocial.kernel.effects import EffectResult, Outcome

    adapter = starter.adapter()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.reconcile(None, None, None))
    assert caught.value.option_id == adapter.option_id

    early = _returns(EffectResult(Outcome.DONE, uuid4()))
    with monkeypatch.context() as patch:
        patch.setattr(starter.adapter, "reconcile", _like(starter.adapter.reconcile, early))
        found = _check(starter)
        assert any(".reconcile: returned instead of raising NotWired" in p for p in found), found

    parts = []
    for item in inspect.signature(EffectResult).parameters.values():
        if item.default is inspect.Parameter.empty:
            parts.append(item.name)
        else:
            default = '""' if item.default == "" else repr(item.default)
            parts.append(f"{item.name}={default}")
    signature = f"`{EffectResult.__name__}({', '.join(parts)})`"
    _guides_say("answers", signature, *(f"`Outcome.{item.name}`" for item in Outcome
                                        if item.name in {"DONE", "REFUSED", "UNKNOWN"}))
    _guides_say("journal", "`reconcile`", "`NotWired`", "`EffectResult`", "`unknown`")


# -- Bluesky 6: a value equal to the maximum ------------------------------


def test_a_value_equal_to_the_maximum_is_allowed_and_a_greater_one_is_not(
    tmp_path: Path,
) -> None:
    from kazsocial.testing.profiles import profile_problems

    name, maximum = "cove", 500
    dest = _copy(tmp_path / name, name)
    package = dest / f"kazsocial_{name}_network"
    settings = package / "settings.py"
    settings.write_text(
        settings.read_text(encoding="utf-8").replace(
            "SETTINGS: tuple[Setting, ...] = (\n",
            "SETTINGS: tuple[Setting, ...] = (\n"
            f'    Setting("{name}.post.max", Bilingual("Longest post", "أطول منشور"),\n'
            f"            maximum={maximum}),\n", 1,
        ), encoding="utf-8",
    )
    profile = next((package / "profiles").glob("*.toml"))
    text = profile.read_text(encoding="utf-8")
    try:
        module, installed = _load(dest, name)
        for value in (maximum, maximum + 1):
            profile.write_text(
                text.replace("[settings]\n", f'[settings]\n"{name}.post.max" = {value}\n', 1),
                encoding="utf-8",
            )
            found = profile_problems(module, installed)
            if value == maximum:
                assert found == []
            else:
                assert any("is beyond its floor" in p for p in found), found
    finally:
        _unload(dest, name)
    _guides_say("journal", f"`{settings.name}`")


# -- Bluesky 11: a monitored email is an input, not a number ---------------


def test_the_contact_email_is_an_input_the_organisation_supplies(starter) -> None:
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
    from kazsocial.testing.profiles import _SAFE, examine_profile, read_profile

    setting = next(s for s in starter.settings.SETTINGS if s.value_type == "email")
    assert setting.maximum is None and setting.minimum is None
    assert _SAFE.fullmatch("team@example.com") is None

    registries = registries_at_start(starter.installed)
    profiles = load_registered(starter.installed)
    profile = profiles[f"{NAME}.profile"]
    assert setting.id in profile.inputs

    def apply(supplied) -> list[str]:
        written: list[str] = []
        apply_profile(
            profile, profiles, starter.installed, registries,
            "00000000-0000-7000-8000-000000000010", written.append, supplied=supplied,
        )
        return written

    assert apply({setting.id: "team@example.com"})
    for supplied in (None, {setting.id: "not an address"}):
        with pytest.raises(ProfileRefused):
            apply(supplied)

    # Under [settings], ``inputs`` is a setting nobody declared.
    path = next((starter.dest / PACKAGE / "profiles").glob("*.toml"))
    text = path.read_text(encoding="utf-8")
    line = f'inputs = ["{setting.id}"]\n'
    assert line in text
    moved = text.replace(line, "").replace("[settings]\n", "[settings]\n" + line, 1)
    broken = starter.dest / "moved.toml"
    broken.write_text(moved, encoding="utf-8")
    found = examine_profile(read_profile(broken), profiles, starter.installed, registries)
    assert "Unknown id 'inputs'." in found, found

    sample = setting.id.replace(f"{NAME}.", "place.", 1)
    _guides_say(
        "on", f"`{sample}`", "`value_type`", f"`{setting.value_type}`", "`inputs`",
        "`[settings]`", f"`{_SAFE.pattern}`",
    )


# -- Bluesky 15: the trigger clears, the Python handler raises -------------
# That the check proves the SQL is test_module_template.py::
# test_the_old_deletion_body_fails_the_check, which needs a database.


def test_the_python_deletion_handler_raises_until_wired(starter) -> None:
    from kazsocial.kernel.sql import module_sql
    from kazsocial.testing.network import _KEEP_COPY

    handler = starter.kinds.on_network_deletion
    with pytest.raises(NotWired) as caught:
        asyncio.run(handler(None, "n", "a", "e", "deleted", "now"))
    assert caught.value.option_id == f"{NAME}.deletion"
    # The starter clears text by kazsocial_keep_copy, not by its own trigger.
    assert _KEEP_COPY.search(module_sql(starter.module.path))
    assert _check(starter) == []

    _guides_say("journal", "`NotWired`", "`options_on`", "SQL")
    _guides_say("migrations", f"`{handler.__name__}`", "conv_network_deletions", "`body`")


# -- Bluesky 17: what a profile turns on -----------------------------------


def test_options_on_names_the_module_and_public_actions_and_no_table(starter) -> None:
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import load_registered
    from kazsocial.testing.profiles import examine_profile

    registries = registries_at_start(starter.installed)
    profiles = load_registered(starter.installed)
    profile = profiles[f"{NAME}.profile"]
    kinds = starter.kinds
    held = {item.id for item in kinds.HELD}
    wanted = {starter.module.id} | {a.id for a in kinds.PUBLIC_ACTIONS if a.id not in held}
    assert wanted <= set(profile.options_on)
    assert not held & set(profile.options_on)

    def problems(options_on) -> list[str]:
        changed = type(profile)(**{
            **{f.name: getattr(profile, f.name) for f in fields(profile)},
            "options_on": tuple(options_on),
        })
        return examine_profile(changed, profiles, starter.installed, registries)

    assert problems(profile.options_on) == []
    table = f"{NAME}.table.notes"
    assert f"A table is not a choice: '{table}'." in problems((*profile.options_on, table))
    one_held = sorted(held)[0]
    assert any(one_held in p and "stays off" in p for p in problems((*profile.options_on, one_held)))
    without_module = problems(o for o in profile.options_on if o != starter.module.id)
    assert any(f"must turn '{starter.module.id}' on" in p for p in without_module)

    # The starter's path needs a local model, and its profile turns it on.
    local = next(o for o in profile.options_on if o.startswith("model.provider."))
    _guides_say("on", "`options_on`", f"`{local}`")
    _guides_say("journal", "`options_on`")
    _guides_say("answers", "`options_on`", "`send_private`", "`fetch_new`")
