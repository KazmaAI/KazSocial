"""Profiles: load, check, and refuse before anything is written."""

from __future__ import annotations

from pathlib import Path

import pytest

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.loader import find_modules
from kazmax.kernel.registry import registries_at_start
from kazmax.modules.profiles.ports import Profile, ProfileRefused
from kazmax.modules.profiles.services.profiles import (
    apply_profile,
    examine,
    load_profile,
    load_registered,
)

_MODULES = find_modules()
_REGISTRIES = registries_at_start(_MODULES)


def _profile(profile_id: str = "profiles.trial", **kwargs: object) -> Profile:
    base = dict(title=B("Trial", "تجربة"), version="1")
    base.update(kwargs)
    return Profile(profile_id, **base)  # type: ignore[arg-type]


def _codes(profile: Profile, profiles: dict[str, Profile] | None = None) -> list[str]:
    found, _resolved = examine(profile, profiles or {}, _MODULES, _REGISTRIES)
    return [item.code for item in found]


def test_a_profile_file_loads_its_title_in_both_languages(tmp_path: Path) -> None:
    """The file is the profile. The title is English and Arabic."""
    path = tmp_path / "profiles.trial.toml"
    path.write_text(
        'id = "profiles.trial"\nversion = "1"\n'
        'title_en = "Trial"\ntitle_ar = "تجربة"\n'
        'modules = ["i18n"]\n'
        '[[notices]]\nen = "Read this first."\nar = "اقرأ هذا أولا."\n',
        encoding="utf-8",
    )
    loaded = load_profile(path)
    assert loaded.id == "profiles.trial"
    assert loaded.title.en == "Trial"
    assert loaded.title.ar == "تجربة"
    assert loaded.notices[0].text.ar == "اقرأ هذا أولا."


def test_turning_on_a_module_turns_on_what_it_requires_and_its_floors() -> None:
    """conversations brings its requirements. Its floors are on. Instagram is not."""
    _found, resolved = examine(
        _profile(modules=("conversations",)), {}, _MODULES, _REGISTRIES)
    assert resolved is not None
    assert "conversations" in resolved.modules
    assert "privacy" in resolved.modules
    assert "storage" in resolved.modules
    assert "networks.instagram" not in resolved.modules
    assert "conversations.floor.private_opt_out" in resolved.options_on
    assert "conversations.floor.reply_window" in resolved.options_on


def test_an_unknown_id_is_named() -> None:
    found, resolved = examine(
        _profile(options_on=("no.such.option",)), {}, _MODULES, _REGISTRIES)
    assert resolved is None
    assert found[0].code == "unknown_id"
    assert "no.such.option" in found[0].message.en
    assert "no.such.option" in found[0].message.ar


def test_a_missing_module_is_refused_before_anything_is_written() -> None:
    written: list[str] = []
    with pytest.raises(ProfileRefused) as caught:
        apply_profile(
            _profile(modules=("networks.missing",)), {}, _MODULES, _REGISTRIES,
            "00000000-0000-7000-8000-000000000010", written.append)
    assert written == []
    assert caught.value.problem.code == "missing_module"
    assert "networks.missing" in caught.value.problem.message.en
    assert "networks.missing" in caught.value.problem.message.ar


def test_an_option_needs_its_module() -> None:
    found, _resolved = examine(
        _profile(modules=("i18n",), options_on=("conversations.floor.reply_window",)),
        {}, _MODULES, _REGISTRIES)
    assert found[0].code == "needs_module"
    assert "conversations" in found[0].message.en
    assert "conversations" in found[0].message.ar


def test_a_floor_cannot_be_turned_off() -> None:
    found, _resolved = examine(
        _profile(options_off=("x.floor.engaged_first",)), {}, _MODULES, _REGISTRIES)
    assert found[0].code == "floor_off"
    assert "x.floor.engaged_first" in found[0].message.en
    assert "x.floor.engaged_first" in found[0].message.ar


def test_a_setting_cannot_go_beyond_its_floor() -> None:
    found, _resolved = examine(
        _profile(
            modules=("conversations",),
            settings=(("conversations.private_text.max_days", 31),)),
        {}, _MODULES, _REGISTRIES)
    assert found[0].code == "beyond_floor"
    assert "conversations.private_text.max_days" in found[0].message.en
    assert found[0].message.ar
    _ok, resolved = examine(
        _profile(
            modules=("conversations",),
            settings=(("conversations.private_text.max_days", 30),)),
        {}, _MODULES, _REGISTRIES)
    assert resolved is not None
    assert ("conversations.private_text.max_days", 30) in resolved.settings


def test_an_option_waiting_on_x_cannot_be_turned_on() -> None:
    found, _resolved = examine(
        _profile(modules=("networks.x",), options_on=("x.workflow.lists.members",)),
        {}, _MODULES, _REGISTRIES)
    assert found[0].code == "held"
    assert "x.workflow.lists.members" in found[0].message.en
    assert "X" in found[0].message.ar or "يجيب" in found[0].message.ar


def test_a_removed_company_watch_is_the_same_refusal() -> None:
    """The company-account watch has no option. Turning the old id on is still refused."""
    found, _resolved = examine(
        _profile(options_on=("x.workflow.monitor.competitor",)), {}, _MODULES, _REGISTRIES)
    assert found[0].code == "held"
    assert "consent" in found[0].message.en
    assert "موافقته" in found[0].message.ar


def test_an_outside_model_is_not_on_by_default() -> None:
    found, _resolved = examine(
        _profile(modules=("models",), options_on=("model.provider.openai",)),
        {}, _MODULES, _REGISTRIES)
    assert found[0].code == "outside_model"
    assert "model.provider.openai" in found[0].message.en
    assert "model.provider.openai" in found[0].message.ar
    _ok, resolved = examine(
        _profile(modules=("models",), options_on=("model.provider.ollama",)),
        {}, _MODULES, _REGISTRIES)
    assert resolved is not None
    assert "model.provider.ollama" in resolved.options_on


_PERSONAL_MODULES = (
    "agent", "audit", "behaviour", "channels", "conversations", "effects", "events",
    "flows", "governor", "identity", "jobs", "knowledge", "memory", "metering",
    "models", "moderation", "networks.x", "observability", "privacy", "scheduling",
    "security", "storage", "tenancy", "tools",
)
_COMPANY_MODULES = tuple(sorted((*_PERSONAL_MODULES, "analytics")))
_CORPORATE_MODULES = tuple(sorted((*_COMPANY_MODULES, "evals")))
_GOVERNMENT_MODULES = tuple(sorted((*_CORPORATE_MODULES, "backups")))
_FLOORS = (
    "conversations.floor.private_opt_out", "conversations.floor.reply_window",
    "x.floor.automated_label", "x.floor.engaged_first", "x.floor.no_impersonation",
    "x.floor.no_sensitive_event", "x.floor.no_uninvited_mention", "x.floor.one_reply",
    "x.floor.private_after_contact", "x.floor.show_before_send",
    "x.floor.user_initiated_follow", "x.floor.user_initiated_like",
    "x.floor.user_initiated_list",
)
_PERSONAL_OPTIONS = tuple(sorted((
    *_FLOORS,
    "channel.telegram", "model.policy.local_only", "model.provider.ollama",
    "x.network", "x.workflow.dm.poll", "x.workflow.mentions.poll",
    "x.workflow.mentions.summon_detection",
)))
_COMPANY_OPTIONS = tuple(sorted((
    *_PERSONAL_OPTIONS,
    "analytics.sentiment.local", "analytics.store.postgres", "channel.teams",
    "governor.quiet_hours", "knowledge.collections",
)))
_CORPORATE_OPTIONS = tuple(sorted((
    *_COMPANY_OPTIONS,
    "audit.export.csv", "audit.export.json", "eval.store.postgres",
    "identity.sso.connections", "metering.quota.enforce",
)))
_GOVERNMENT_OPTIONS = tuple(sorted((
    *_CORPORATE_OPTIONS,
    "governor.circuits", "privacy.legal_holds", "privacy.residency.enforce",
    "privacy.retention.rules",
)))
_OFF = (
    "networks.instagram", "networks.whatsapp", "networks.messenger",
)
_HELD = (
    "x.workflow.lists.members", "x.workflow.spaces.get",
    "x.workflow.draft.from_link", "x.workflow.monitor.competitor",
    "model.provider.openai",
)


def test_the_four_profiles_match_their_declared_sets() -> None:
    """Each shipped profile resolves to the set named here, and to no other.

    Instagram, WhatsApp and Messenger stay off. An outside model stays off.
    The options that wait for X stay off. Private text stays at 30 days.
    """
    loaded = load_registered(_MODULES)
    expect = {
        "profiles.personal": (_PERSONAL_MODULES, _PERSONAL_OPTIONS, "none", "", 1),
        "profiles.company": (_COMPANY_MODULES, _COMPANY_OPTIONS, "required", "", 1),
        "profiles.corporate": (_CORPORATE_MODULES, _CORPORATE_OPTIONS, "required", "", 1),
        "profiles.government": (
            _GOVERNMENT_MODULES, _GOVERNMENT_OPTIONS, "required", "closed", 4),
    }
    for profile_id, (modules, options, approval, circuit, notices) in expect.items():
        found, resolved = examine(loaded[profile_id], loaded, _MODULES, _REGISTRIES)
        assert found == (), profile_id
        assert resolved is not None
        assert resolved.modules == modules
        assert resolved.options_on == options
        assert resolved.options_off == ()
        settings = dict(resolved.settings)
        assert settings["conversations.private_text.max_days"] == 30
        assert settings["governor.public_approval"] == approval
        assert settings.get("governor.circuit.default", "") == circuit
        assert len(resolved.notices) == notices
        for module_id in _OFF:
            assert module_id not in resolved.modules
        for option_id in _HELD:
            assert option_id not in resolved.options_on
        for notice in resolved.notices:
            assert notice.text.en
            assert notice.text.ar
    government = loaded["profiles.government"]
    sources = {notice.source for notice in government.notices}
    assert "https://docs.x.com/developer-guidelines" in sources
    assert "https://whatsappbusiness.com/policy/" in sources
    assert "https://developers.facebook.com/docs/messenger-platform/policy-overview" in sources


def test_an_outside_module_ships_a_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fifth profile arrives through kazmax.modules and is checked like the others."""
    from types import SimpleNamespace

    from kazmax.kernel.loader import MODULES_PACKAGE, MODULES_ROOT, find_modules
    from kazmax.kernel.registry import registries_at_start

    monkeypatch.syspath_prepend(str(tmp_path))
    folder = tmp_path / "outside_profile"
    (folder / "profiles").mkdir(parents=True)
    (folder / "__init__.py").write_text('"""Outside."""\n', encoding="utf-8")
    (folder / "module.toml").write_text(
        'id = "outside"\nversion = "0.1.0"\ntitle_en = "Outside"\ntitle_ar = "خارج"\n'
        'layer = 2\nkernel = ">=0.1,<1"\nrequires = ["storage"]\n',
        encoding="utf-8",
    )
    (folder / "profiles.py").write_text(
        '"""Profiles."""\nfrom kazmax.kernel.i18n import Bilingual as B\n'
        'from kazmax.kernel.registry import Declaration\n'
        'PROFILES = (Declaration("outside.extra", B("Extra", "إضافي")),)\n',
        encoding="utf-8",
    )
    (folder / "profiles" / "outside.extra.toml").write_text(
        'id = "outside.extra"\nversion = "1"\n'
        'title_en = "Extra"\ntitle_ar = "إضافي"\n'
        'modules = ["i18n"]\n',
        encoding="utf-8",
    )
    endpoint = SimpleNamespace(name="outside", value="outside_profile")
    modules = find_modules(MODULES_ROOT, MODULES_PACKAGE, [endpoint])
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    found, resolved = examine(loaded["outside.extra"], loaded, modules, registries)
    assert found == ()
    assert resolved is not None
    assert resolved.modules == ("i18n",)
    assert resolved.version == "1"
    refused = _profile(
        "outside.extra", title=B("Extra", "إضافي"), options_off=("x.floor.one_reply",))
    found, resolved = examine(refused, loaded, modules, registries)
    assert resolved is None
    assert found[0].code == "floor_off"


def test_a_broken_extends_chain_is_refused() -> None:
    child = _profile("profiles.child", extends="profiles.parent")
    parent = _profile("profiles.parent", extends="profiles.child")
    found, _resolved = examine(child, {child.id: child, parent.id: parent}, _MODULES, _REGISTRIES)
    assert found[0].code == "broken_extends"
    assert found[0].message.ar
    missing = _profile("profiles.child", extends="profiles.absent")
    found, _resolved = examine(missing, {}, _MODULES, _REGISTRIES)
    assert found[0].code == "broken_extends"
    assert "profiles.absent" in found[0].message.en
    assert "profiles.absent" in found[0].message.ar
