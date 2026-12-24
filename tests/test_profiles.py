"""Profiles: load, check, and refuse before anything is written."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.profiles.ports import Notice, Profile, ProfileRefused
from kazsocial.modules.profiles.services.profiles import (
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


def test_a_provider_declares_whether_it_runs_here() -> None:
    """Local is a field on the provider. Unknown, and an unknown endpoint, stay outside."""
    _found, local = examine(
        _profile(modules=("models",), options_on=("model.provider.sentence_transformers",)),
        {}, _MODULES, _REGISTRIES)
    assert local is not None
    assert "model.provider.sentence_transformers" in local.options_on
    for option_id in ("model.provider.openai_compatible", "model.provider.custom"):
        found, resolved = examine(
            _profile(modules=("models",), options_on=(option_id,)), {}, _MODULES, _REGISTRIES)
        assert resolved is None
        assert found[0].code == "outside_model"
        assert option_id in found[0].message.en
        assert option_id in found[0].message.ar


def test_government_refuses_to_apply_without_the_residency_region() -> None:
    """The region is an input. Applying without it writes nothing, in both languages."""
    loaded = load_registered(_MODULES)
    written: list[str] = []
    with pytest.raises(ProfileRefused) as caught:
        apply_profile(
            loaded["profiles.government"], loaded, _MODULES, _REGISTRIES,
            "00000000-0000-7000-8000-000000000010", written.append)
    assert written == []
    assert caught.value.problem.code == "missing_input"
    assert "privacy.residency.region" in caught.value.problem.message.en
    assert "privacy.residency.region" in caught.value.problem.message.ar
    written.clear()
    apply_profile(
        loaded["profiles.government"], loaded, _MODULES, _REGISTRIES,
        "00000000-0000-7000-8000-000000000010", written.append,
        supplied={"privacy.residency.region": "SA"})
    assert "privacy.residency.region" in written[0]
    assert "SA" in written[0]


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
    "models", "moderation", "networks.x", "observability", "privacy", "profiles", "scheduling",
    "security", "storage", "tenancy", "tools",
)
_COMPANY_MODULES = tuple(sorted((*_PERSONAL_MODULES, "analytics")))
_CORPORATE_MODULES = tuple(sorted((*_COMPANY_MODULES, "evals")))
_GOVERNMENT_MODULES = tuple(sorted((*_CORPORATE_MODULES, "backups")))
_FLOORS = (
    "conversations.floor.private_opt_out", "conversations.floor.reply_window",
    "x.floor.automated_label", "x.floor.engaged_first", "x.floor.no_impersonation",
    "x.floor.no_sensitive_event", "x.floor.no_uninvited_mention", "x.floor.one_reply",
    "x.floor.post_quota", "x.floor.private_after_contact", "x.floor.show_before_send",
    "x.floor.user_initiated_follow", "x.floor.user_initiated_hide",
    "x.floor.user_initiated_like",
    "x.floor.user_initiated_list",
)
_PERSONAL_OPTIONS = tuple(sorted((
    *_FLOORS,
    "channel.telegram", "conversations.approval.reply",
    "conversations.approval.send_private", "model.policy.local_only", "model.provider.ollama",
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
    "governor.circuits", "privacy.residency.enforce",
    "privacy.retention.set", "privacy.retention.sweep",
    "privacy.legal_holds.place", "privacy.legal_holds.precedence",
    "privacy.legal_holds.release",
)))
_OFF = (
    "networks.instagram", "networks.whatsapp", "networks.messenger",
)
_HELD = (
    "x.workflow.lists.members", "x.workflow.spaces.get",
    "x.workflow.draft.from_link", "x.workflow.monitor.competitor",
    "model.provider.openai",
)


_UNWIRED_GOVERNMENT = (
    "privacy.retention.set",
    "privacy.retention.sweep",
    "privacy.legal_holds.place",
    "privacy.legal_holds.precedence",
    "privacy.legal_holds.release",
)


def test_terms_need_an_https_page_and_a_date() -> None:
    """A network profile's terms need both languages, an https page, and a date.

    A file path is not a page. The check cannot prove the page is the
    platform's own. A person confirms that. The guide says so.
    """
    settings = (
        ("governor.public_approval", "none"),
        ("governor.circuit.default", "open"),
    )
    dated = Notice(
        B("Read on 16 December 2026.", "تاريخ القراءة 16 ديسمبر 2026."),
        "https://docs.x.com/developer-guidelines",
    )
    path = Notice(
        B("Read on 16 December 2026.", "تاريخ القراءة 16 ديسمبر 2026."),
        "docs/08-modules.md",
    )
    undated = Notice(
        B("The terms were read.", "قُرئت الشروط."),
        "https://docs.x.com/developer-guidelines",
    )
    base = dict(
        modules=("networks.x",),
        options_on=("x.network", "conversations.approval.reply"),
        settings=settings,
    )
    assert _codes(_profile(notices=(path,), **base)) == ["platform_terms"]
    assert _codes(_profile(notices=(undated,), **base)) == ["platform_terms"]
    assert _codes(_profile(notices=(dated,), **base)) == []


def test_a_profile_that_uses_a_network_must_turn_its_option_on() -> None:
    """Using a network without its network option is refused."""
    profile = _profile(
        modules=("networks.x",),
        options_on=("conversations.approval.reply",),
        settings=(
            ("governor.public_approval", "none"),
            ("governor.circuit.default", "open"),
        ),
        notices=(Notice(
            B("Read on 16 December 2026.", "تاريخ القراءة 16 ديسمبر 2026."),
            "https://docs.x.com/developer-guidelines",
        ),),
    )
    assert any("x.network" in item for item in _codes(profile) or [""]) or any(
        "must turn" in item for item in [
            problem.message.en for problem in examine(
                profile, {}, _MODULES, _REGISTRIES,
            )[0]
        ]
    )


def test_an_unwired_option_is_a_notice_not_a_refusal() -> None:
    """Retention and legal holds are named, and the profile is still applied.

    The five operations are stubs. A notice in both languages, with its own
    code, says turning one on does not put it in force. It is not a refusal.
    """
    loaded = load_registered(_MODULES)
    profile = loaded["profiles.government"]
    found, resolved = examine(profile, loaded, _MODULES, _REGISTRIES)
    assert found == ()
    assert resolved is not None
    named = [notice for notice in resolved.notices if notice.code == "option_not_wired"]
    english = " ".join(notice.text.en for notice in named)
    arabic = " ".join(notice.text.ar for notice in named)
    for option_id in _UNWIRED_GOVERNMENT:
        assert option_id in english, english
        assert option_id in arabic, arabic
    written: list[str] = []
    applied = apply_profile(
        profile, loaded, _MODULES, _REGISTRIES,
        "00000000-0000-7000-8000-0000000000aa", written.append,
        supplied={"privacy.residency.region": "home"},
    )
    shown = " ".join(
        notice.text.en for notice in applied.notices if notice.code == "option_not_wired"
    )
    for option_id in _UNWIRED_GOVERNMENT:
        assert option_id in shown
    from kazsocial.kernel.options import Status
    from kazsocial.kernel.registry import RegistryKind
    from kazsocial.testing.profiles import profile_notices

    for profile_id in (
        "profiles.personal", "profiles.company", "profiles.corporate", "profiles.government",
    ):
        item = loaded[profile_id]
        problems, resolved_item = examine(item, loaded, _MODULES, _REGISTRIES)
        assert problems == (), profile_id
        assert resolved_item is not None
        english = " ".join(
            notice.text.en for notice in resolved_item.notices
            if notice.code == "option_not_wired"
        )
        checked = " ".join(str(row) for row in profile_notices(
            item, loaded, _MODULES, _REGISTRIES,
        ))
        for option_id in resolved_item.stored_options:
            entry = _REGISTRIES.get(RegistryKind.OPTIONS, option_id)
            if entry.value.status is Status.WIRED:
                continue
            assert option_id in english, (profile_id, option_id)
            assert option_id in checked, (profile_id, option_id)


def test_the_four_profiles_match_their_declared_sets() -> None:
    """Each shipped profile resolves to the set named here, and to no other.

    Instagram, WhatsApp and Messenger stay off. An outside model stays off.
    The options that wait for X stay off. Private text stays at 30 days.
    """
    loaded = load_registered(_MODULES)
    expect = {
        "profiles.personal": (_PERSONAL_MODULES, _PERSONAL_OPTIONS, "none", "open", 1),
        "profiles.company": (_COMPANY_MODULES, _COMPANY_OPTIONS, "required", "open", 1),
        "profiles.corporate": (_CORPORATE_MODULES, _CORPORATE_OPTIONS, "required", "open", 1),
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
        authored = [notice for notice in resolved.notices if not notice.code]
        assert len(authored) == notices
        if profile_id == "profiles.government":
            assert resolved.inputs == ("privacy.residency.region",)
        else:
            assert resolved.inputs == ()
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
    """A fifth profile arrives through kazsocial.modules and is checked like the others."""
    from types import SimpleNamespace

    from kazsocial.kernel.loader import MODULES_PACKAGE, MODULES_ROOT, find_modules
    from kazsocial.kernel.registry import registries_at_start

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
        '"""Profiles."""\nfrom kazsocial.kernel.i18n import Bilingual as B\n'
        'from kazsocial.kernel.registry import Declaration\n'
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


def test_an_organisation_cannot_store_a_floor_a_held_option_or_a_bound() -> None:
    """The service refuses the same writes the database refuses, and writes nothing."""
    from kazsocial.modules.profiles.services.profiles import (
        choice_sql, module_choice_sql, setting_choice_sql,
    )

    tenant = "00000000-0000-7000-8000-000000000010"
    with pytest.raises(ProfileRefused) as caught:
        choice_sql(_REGISTRIES, tenant, "x.floor.engaged_first", False)
    assert caught.value.problem.code == "floor_off"
    assert "x.floor.engaged_first" in caught.value.problem.message.ar
    with pytest.raises(ProfileRefused) as caught:
        choice_sql(_REGISTRIES, tenant, "x.floor.engaged_first", True)
    assert caught.value.problem.code == "floor_off"
    with pytest.raises(ProfileRefused) as caught:
        choice_sql(_REGISTRIES, tenant, "x.workflow.lists.members", True)
    assert caught.value.problem.code == "held"
    assert "list" in caught.value.problem.message.en
    assert "القائمة" in caught.value.problem.message.ar
    held_off = choice_sql(_REGISTRIES, tenant, "x.workflow.lists.members", False)
    assert "x.workflow.lists.members" in held_off
    turned = choice_sql(_REGISTRIES, tenant, "channel.telegram", False)
    assert "channel.telegram" in turned
    with pytest.raises(ProfileRefused) as caught:
        setting_choice_sql(_REGISTRIES, tenant, "conversations.private_text.max_days", 400)
    assert caught.value.problem.code == "beyond_floor"
    assert "7" in setting_choice_sql(
        _REGISTRIES, tenant, "conversations.private_text.max_days", 7)
    enabled = {module.id for module in _MODULES}
    with pytest.raises(ProfileRefused) as caught:
        module_choice_sql(_MODULES, enabled, tenant, "storage", False)
    assert caught.value.problem.code == "module_required"
    assert "storage" in caught.value.problem.message.en
    assert "storage" in caught.value.problem.message.ar
    assert "i18n" in module_choice_sql(_MODULES, enabled, tenant, "i18n", False)


def test_applying_does_not_store_a_floor() -> None:
    """Floors stay in the effective set and stay out of the statement that writes rows."""
    from kazsocial.modules.profiles.services.profiles import application_sql

    _found, resolved = examine(
        _profile(modules=("conversations",)), {}, _MODULES, _REGISTRIES)
    assert resolved is not None
    sql = application_sql(resolved, "00000000-0000-7000-8000-000000000010")
    assert "conversations.floor.reply_window" in resolved.options_on
    assert "conversations.floor.reply_window" not in resolved.stored_options
    assert "conversations.floor.reply_window" not in sql


def test_the_installer_copies_registries_and_an_outside_module(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Floors, held ids, requires, bounds and the module catalogue come from the registries.

    A private action is an option in the catalogue. It is not a public action.
    """
    from types import SimpleNamespace

    from kazsocial.kernel.loader import MODULES_PACKAGE, MODULES_ROOT, find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import install_rules

    sql = install_rules(_REGISTRIES, _MODULES)
    assert "kazsocial_install_rules" in sql
    assert '"entry_id":"x.floor.engaged_first"' in sql
    assert '"entry_id":"x.workflow.lists.members"' in sql
    assert '"kind":"held"' in sql
    assert '"key":"conversations.private_text.max_days"' in sql
    assert '"maximum":30' in sql
    assert '"module_id":"tenancy","requires_id":"storage"' in sql
    assert '"action_id":"conversations.reply","module_id":"conversations"' in sql
    public = sql.split("::jsonb")[3]
    catalog = sql.split("::jsonb")[5]
    private_row = (
        '"action_id":"conversations.send_private",'
        '"module_id":"conversations","visibility":"private"'
    )
    assert "x.bookmark" not in public
    assert private_row in public
    assert private_row.replace('"private"', '"public"') not in public
    assert "governor.role_grant" not in public
    assert '"entry_id":"approvals.governor.role_grant"' in catalog
    assert '"entry_id":"privacy.residency.region"' in catalog
    assert '"kind":"network"' in catalog
    monkeypatch.syspath_prepend(str(tmp_path))
    folder = tmp_path / "outside_locks"
    folder.mkdir()
    (folder / "__init__.py").write_text('"""Outside."""\n', encoding="utf-8")
    (folder / "module.toml").write_text(
        'id = "outside"\nversion = "0.1.0"\ntitle_en = "Outside"\ntitle_ar = "خارج"\n'
        'layer = 2\nkernel = ">=0.1,<1"\nrequires = ["storage"]\n',
        encoding="utf-8",
    )
    (folder / "kinds.py").write_text(
        '"""Kinds."""\n'
        "from kazsocial.kernel.i18n import Bilingual as B\n"
        "from kazsocial.kernel.registry import Declaration\n"
        'FLOORS = (Declaration("outside.floor.keep", B("Keep", "أبق")),)\n'
        'HELD = (Declaration("outside.held.wait", B("Wait", "انتظر")),)\n',
        encoding="utf-8",
    )
    endpoint = SimpleNamespace(name="outside", value="outside_locks")
    modules = find_modules(MODULES_ROOT, MODULES_PACKAGE, [endpoint])
    outside = install_rules(registries_at_start(modules), modules)
    assert '"entry_id":"outside.floor.keep"' in outside
    assert '"kind":"floor"' in outside
    assert '"entry_id":"outside.held.wait"' in outside
    assert '"module_id":"outside","requires_id":"storage"' in outside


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


def test_a_declared_action_without_a_binding_is_refused() -> None:
    """A stub that only names ACTION_KINDS is not a running action."""
    found, resolved = examine(
        _profile(
            modules=("networks.x",),
            options_on=("x.network", "x.approval.quote"),
            settings=(
                ("governor.circuit.default", "closed"),
                ("governor.public_approval", "required"),
            ),
            notices=(Notice(B("X terms were read.", "قُرئت شروط إكس."), "docs/08-modules.md"),),
        ),
        {}, _MODULES, _REGISTRIES,
    )
    assert resolved is None
    assert "unbound_action" in _codes(_profile(
        modules=("networks.x",),
        options_on=("x.network", "x.approval.quote"),
        settings=(
            ("governor.circuit.default", "closed"),
            ("governor.public_approval", "required"),
        ),
        notices=(Notice(B("X terms were read.", "قُرئت شروط إكس."), "docs/08-modules.md"),),
    ))
    assert any(item.code == "unbound_action" for item in found)


def test_a_table_is_not_a_choice() -> None:
    found, resolved = examine(
        _profile(modules=("privacy",), options_on=("privacy.legal_holds",)),
        {}, _MODULES, _REGISTRIES,
    )
    assert resolved is None
    assert any(item.code == "table_off" for item in found), found


def test_a_profile_that_turns_nothing_on_is_refused() -> None:
    found, resolved = examine(_profile(), {}, _MODULES, _REGISTRIES)
    assert resolved is None
    assert found[0].code == "turns_on_nothing"
    assert found[0].message.ar


def test_a_network_profile_must_set_the_circuit_and_the_approval() -> None:
    """A second network profile is not a merge. The profile itself must set both."""
    found, resolved = examine(
        _profile(modules=("networks.x",)), {}, _MODULES, _REGISTRIES)
    assert resolved is None
    assert [item.code for item in found].count("network_governor") == 2
    assert "governor.circuit.default" in found[0].message.en
    assert found[0].message.ar
    found, resolved = examine(
        _profile(
            modules=("networks.x",),
            options_on=("x.network", "conversations.approval.reply"),
            settings=(
                ("governor.circuit.default", "closed"),
                ("governor.public_approval", "required"),
            ),
            notices=(Notice(
                B("Read on 16 December 2026.", "قُرئ في 16 ديسمبر 2026."),
                "https://docs.x.com/developer-guidelines",
            ),),
        ),
        {}, _MODULES, _REGISTRIES)
    assert found == (), [item.code for item in found]
    assert resolved is not None
    found, resolved = examine(
        _profile(
            modules=("networks.x",),
            settings=(
                ("governor.circuit.default", "closed"),
                ("governor.public_approval", "required"),
            ),
        ),
        {}, _MODULES, _REGISTRIES)
    assert resolved is None
    assert "network_action" in [item.code for item in found]


def test_an_email_is_a_declared_type_and_the_token_pattern_stays() -> None:
    """An address with @ and a hyphen is an email. The token pattern is not widened."""
    from kazsocial.kernel.registry import Registered, Registries, RegistryKind
    from kazsocial.modules.profiles.services.profiles import _SAFE, setting_choice_sql, setting_refusal
    from kazsocial.modules.tenancy.settings import Setting

    assert _SAFE.pattern == "[A-Za-z0-9_.]+"
    tenant = "00000000-0000-7000-8000-000000000010"
    address = "user-name@example.com"
    found, resolved = examine(
        _profile(modules=("tenancy",), settings=(("tenancy.contact.email", address),)),
        {}, _MODULES, _REGISTRIES)
    assert found == ()
    assert resolved is not None
    written: list[str] = []
    apply_profile(
        _profile(modules=("tenancy",), settings=(("tenancy.contact.email", address),)),
        {}, _MODULES, _REGISTRIES, tenant, written.append)
    assert address in written[0]
    assert "@" not in _SAFE.pattern
    for bad in ("not an email", "مستخدم@example.com", "a b@example.com"):
        found, resolved = examine(
            _profile(modules=("tenancy",), settings=(("tenancy.contact.email", bad),)),
            {}, _MODULES, _REGISTRIES)
        assert resolved is None
        assert found[0].code == "bad_type"
        assert found[0].message.ar
    found, resolved = examine(
        _profile(modules=("governor",), settings=(("governor.public_approval", "a@b.co"),)),
        {}, _MODULES, _REGISTRIES)
    assert resolved is None
    assert found[0].code == "bad_type"
    sql = setting_choice_sql(_REGISTRIES, tenant, "tenancy.contact.email", address)
    assert address in sql
    with pytest.raises(ProfileRefused) as caught:
        setting_choice_sql(_REGISTRIES, tenant, "governor.circuit.default", "wide open")
    assert caught.value.problem.code == "bad_type"
    flag = Setting("tenancy.flag.on", B("Flag", "علم"), value_type="boolean")
    registries = Registries((Registered(RegistryKind.SETTINGS, flag.id, "tenancy", flag),))
    assert setting_refusal(registries, flag.id, True) is None
    refused = setting_refusal(registries, flag.id, "true")
    assert refused is not None and refused.code == "bad_type"


def _ships(monkeypatch: pytest.MonkeyPatch, **made_up: str) -> None:
    """Say each named module ships a made-up profile, as the database catalogue must."""
    from kazsocial.modules.profiles.services import profiles as service

    real = service._shipped_profile_ids

    def shipped(module_id, modules):
        found = real(module_id, modules)
        return (*found, made_up[module_id]) if module_id in made_up else found

    monkeypatch.setattr(service, "_shipped_profile_ids", shipped)


def test_adding_a_module_reuses_the_same_refusals_and_writes_nothing(monkeypatch) -> None:
    """Held, floor, bound, outside model, missing module and a changed setting write nothing."""
    from kazsocial.modules.profiles.services.profiles import add_module, remove_module

    tenant = "00000000-0000-7000-8000-000000000010"
    written: list[str] = []

    def query(_sql: str) -> str:
        return "[]"

    def refused(*args: object, **kwargs: object):
        written.clear()
        kwargs.setdefault("query", query)
        with pytest.raises(ProfileRefused) as caught:
            add_module(  # type: ignore[arg-type]
                *args, _MODULES, _REGISTRIES, tenant, written.append, **kwargs)
        assert written == []
        assert caught.value.problem.message.ar
        return caught.value.problem

    missing = refused("networks.missing", {})
    assert missing.code == "missing_module"
    assert "Install the module" in missing.message.en
    held = refused(
        "networks.x", {}, options_on=("x.workflow.lists.members",),
        settings={
            "governor.circuit.default": "closed",
            "governor.public_approval": "required",
        },
    )
    assert held.code == "held"
    assert "Do not turn it on" in held.message.en
    floor = _profile(
        "profiles.floor", modules=("conversations",), options_off=("x.floor.engaged_first",),
    )
    with monkeypatch.context() as patch:
        _ships(patch, conversations=floor.id)
        loosened = refused("conversations", {floor.id: floor}, profile_id=floor.id)
    assert loosened.code == "floor_off"
    assert "Leave the floor out" in loosened.message.en
    beyond = refused(
        "conversations", {}, settings={"conversations.private_text.max_days": 31},
    )
    assert beyond.code == "beyond_floor"
    outside = refused("models", {}, options_on=("model.provider.openai",))
    assert outside.code == "outside_model"
    assert "Leave the outside model out" in outside.message.en
    def stored(sql: str) -> str:
        assert "kazsocial_tenant_settings_json" in sql
        return '[{"key": "governor.public_approval", "value": "required"}]'

    changed = refused(
        "governor", {},
        settings={"governor.public_approval": "none"},
        query=stored,
    )
    assert changed.code == "setting_changed"
    assert "reset true" in changed.message.en
    assert "reset" in changed.message.ar
    governor = refused("networks.x", {})
    assert governor.code == "network_governor"
    needs = _profile("profiles.needs", modules=("privacy",), inputs=("privacy.residency.region",))
    with monkeypatch.context() as patch:
        _ships(patch, privacy=needs.id)
        unset = refused("privacy", {needs.id: needs}, profile_id=needs.id)
    assert unset.code == "missing_input"
    assert "Supply the input" in unset.message.en
    kept = refused(
        "i18n", {}, existing_modules={"i18n": False},
    )
    assert kept.code == "choice_kept"


def test_adding_a_network_keeps_governor_settings_the_organisation_already_set() -> None:
    """Already-set keys are not in the statement. A repeated shape is an insert of what is missing."""
    from kazsocial.modules.profiles.services.profiles import add_module

    tenant = "00000000-0000-7000-8000-000000000010"
    written: list[str] = []

    def stored(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        assert sql == f"select kazsocial_tenant_settings_json('{tenant}'::uuid)::text"
        return (
            '[{"key": "governor.circuit.default", "value": "open"},'
            ' {"key": "governor.public_approval", "value": "none"}]'
        )

    add_module(
        "networks.x", {}, _MODULES, _REGISTRIES, tenant, written.append,
        options_on=("x.network",), query=stored,
    )
    assert "kazsocial_add_module" in written[0]
    assert "governor.circuit.default" not in written[0]
    assert "governor.public_approval" not in written[0]
    assert "where not exists" not in written[0]
    sql = Path("src/kazsocial/modules/profiles/migrations/0007_add_module.sql").read_text(encoding="utf-8")
    assert "delete from" not in sql.lower()
    assert "where not exists" in sql
    assert "The organisation already set" in sql
    assert "الجهة ضبطت" in sql


def test_adding_a_module_that_is_not_a_network_ignores_stored_governor_settings() -> None:
    """Stored governor values are consulted only for a network addition.

    Adding ``i18n`` to an organisation that already set the circuit and the
    approval does not require the addition to include ``governor``. The stored
    values are not written again.
    """
    from kazsocial.modules.profiles.services.profiles import add_module

    tenant = "00000000-0000-7000-8000-000000000010"
    written: list[str] = []

    def stored(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        return (
            '[{"key": "governor.circuit.default", "value": "closed"},'
            ' {"key": "governor.public_approval", "value": "required"}]'
        )

    resolved = add_module(
        "i18n", {}, _MODULES, _REGISTRIES, tenant, written.append, query=stored,
    )
    assert "i18n" in resolved.modules
    assert "kazsocial_add_module" in written[0]
    assert "governor.circuit.default" not in written[0]
    assert "governor.public_approval" not in written[0]


def test_a_caller_map_cannot_hide_or_change_a_stored_setting(monkeypatch) -> None:
    """Settings come from kazsocial_tenant_settings_json. A caller map is not an argument.

    A map that says the approval is already ``none`` would hide the conflict.
    A map that says the private-text cap is already 7 would omit that setting.
    """
    from kazsocial.modules.profiles.services.profiles import add_module

    assert "existing_settings" not in inspect.signature(add_module).parameters
    tenant = "00000000-0000-7000-8000-000000000010"
    stale = {
        "governor.public_approval": "none",
        "conversations.private_text.max_days": 7,
    }
    seen: list[str] = []

    def query(sql: str) -> str:
        seen.append(sql)
        if len(seen) == 1:
            return '[{"key": "governor.public_approval", "value": "required"}]'
        return "[]"

    written: list[str] = []
    with pytest.raises(TypeError):
        add_module(  # type: ignore[call-arg]
            "governor", {}, _MODULES, _REGISTRIES, tenant, written.append,
            query=query, existing_settings=stale,
        )
    with pytest.raises(ProfileRefused) as caught:
        add_module(
            "governor", {}, _MODULES, _REGISTRIES, tenant, written.append,
            query=query, settings={"governor.public_approval": "none"},
        )
    assert written == []
    assert caught.value.problem.code == "setting_changed"
    assert "kazsocial_tenant_settings_json" in seen[0]
    profile = _profile(
        "profiles.cap", modules=("conversations",),
        settings=(("conversations.private_text.max_days", 7),),
    )
    written.clear()
    _ships(monkeypatch, conversations=profile.id)
    add_module(
        "conversations", {profile.id: profile}, _MODULES, _REGISTRIES, tenant,
        written.append, query=query, profile_id=profile.id,
    )
    assert "conversations.private_text.max_days" in written[0]
    assert '"conversations.private_text.max_days": 7' in written[0]
    assert stale["governor.public_approval"] == "none"


def test_add_module_and_remove_module_are_wired() -> None:
    """The two operations run. Their options are wired. They are not adapters."""
    from kazsocial.kernel.options import Status
    from kazsocial.options.registry import by_id

    found = by_id()
    assert found["profiles.add_module"].status is Status.WIRED
    assert found["profiles.remove_module"].status is Status.WIRED
    assert ".adapters." not in found["profiles.add_module"].anchor
    assert ".adapters." not in found["profiles.remove_module"].anchor


def test_removing_a_required_module_writes_nothing() -> None:
    """A module another enabled module needs stays on. The statement does not delete rows."""
    from kazsocial.modules.profiles.services.profiles import remove_module

    tenant = "00000000-0000-7000-8000-000000000010"
    written: list[str] = []
    with pytest.raises(ProfileRefused) as caught:
        remove_module(
            "storage", _MODULES, _REGISTRIES, tenant, written.append,
            enabled_ids={module.id for module in _MODULES},
        )
    assert written == []
    assert caught.value.problem.code == "module_required"
    assert caught.value.problem.message.ar
    remove_module("i18n", _MODULES, _REGISTRIES, tenant, written.append, enabled_ids=())
    assert "kazsocial_remove_module" in written[0]
    assert "delete" not in written[0].lower()


def test_another_modules_profile_cannot_skip_required_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """desk.profile cannot add place.network, and a child keeps the inherited email.

    The caller may name options and governor settings. That does not drop
    tenancy.contact.email. Two profiles mean the caller names one.
    """
    import sys

    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import load_manifest
    from kazsocial.kernel.options import Option
    from kazsocial.kernel.registry import Registered, RegistryKind, Registries
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered

    monkeypatch.syspath_prepend(str(tmp_path))
    for package in ("place_mod", "desk_mod"):
        sys.modules.pop(package, None)
    place = tmp_path / "place_mod"
    desk = tmp_path / "desk_mod"
    (place / "profiles").mkdir(parents=True)
    (desk / "profiles").mkdir(parents=True)
    (place / "__init__.py").write_text('"""Place."""\n', encoding="utf-8")
    (desk / "__init__.py").write_text('"""Desk."""\n', encoding="utf-8")
    (place / "module.toml").write_text(
        'id = "place.network"\nversion = "0.1.0"\n'
        'title_en = "Place"\ntitle_ar = "مكان"\n'
        'layer = 6\nkernel = ">=0.1,<1"\n'
        'requires = ["tenancy", "governor"]\nprefixes = ["place."]\n',
        encoding="utf-8",
    )
    (desk / "module.toml").write_text(
        'id = "desk.channel"\nversion = "0.1.0"\n'
        'title_en = "Desk"\ntitle_ar = "مكتب"\n'
        'layer = 6\nkernel = ">=0.1,<1"\n'
        'requires = ["storage"]\nprefixes = ["desk."]\n',
        encoding="utf-8",
    )
    (place / "profiles.py").write_text(
        '"""Profiles."""\nfrom kazsocial.kernel.i18n import Bilingual as B\n'
        'from kazsocial.kernel.registry import Declaration\n'
        'PROFILES = (\n'
        '    Declaration("place.parent", B("Place parent", "أصل المكان")),\n'
        '    Declaration("place.child", B("Place child", "فرع المكان")),\n'
        ')\n',
        encoding="utf-8",
    )
    (desk / "profiles.py").write_text(
        '"""Profiles."""\nfrom kazsocial.kernel.i18n import Bilingual as B\n'
        'from kazsocial.kernel.registry import Declaration\n'
        'PROFILES = (Declaration("desk.profile", B("Desk channel", "قناة مكان")),)\n',
        encoding="utf-8",
    )
    (place / "profiles" / "place.parent.toml").write_text(
        'id = "place.parent"\nversion = "1"\n'
        'title_en = "Place parent"\ntitle_ar = "أصل المكان"\n'
        'modules = ["governor"]\n'
        'inputs = ["tenancy.contact.email"]\n'
        '[settings]\n'
        '"governor.public_approval" = "required"\n'
        '"governor.circuit.default" = "closed"\n',
        encoding="utf-8",
    )
    (place / "profiles" / "place.child.toml").write_text(
        'id = "place.child"\nversion = "1"\nextends = "place.parent"\n'
        'title_en = "Place child"\ntitle_ar = "فرع المكان"\n'
        'modules = ["place.network"]\n'
        'options_on = ["place.network", "place.reply"]\n',
        encoding="utf-8",
    )
    (desk / "profiles" / "desk.profile.toml").write_text(
        'id = "desk.profile"\nversion = "1"\n'
        'title_en = "Desk channel"\ntitle_ar = "قناة مكان"\n'
        'modules = ["desk.channel"]\n'
        'options_on = ["desk.channel"]\n',
        encoding="utf-8",
    )
    modules = (
        *_MODULES,
        ModuleInfo(load_manifest(place / "module.toml"), "place_mod", place, False),
        ModuleInfo(load_manifest(desk / "module.toml"), "desk_mod", desk, False),
    )
    option = Option(
        "place.network", "place.network", B("Place", "مكان"),
        "py:place_mod.adapters.network:PlaceNetwork",
    )
    action = Option(
        "place.reply", "place.network", B("Reply", "رد"),
        "py:place_mod.adapters.network:PlaceNetwork.reply",
        action="place.reply",
    )
    registries = Registries((
        *_REGISTRIES.entries,
        Registered(RegistryKind.OPTIONS, option.id, "place.network", option),
        Registered(RegistryKind.OPTIONS, action.id, "place.network", action),
    ))
    loaded = load_registered(modules)
    tenant = "00000000-0000-7000-8000-000000000010"
    governor = {
        "governor.circuit.default": "closed",
        "governor.public_approval": "required",
    }

    def query(_sql: str) -> str:
        return "[]"

    written: list[str] = []
    with pytest.raises(ProfileRefused) as foreign:
        add_module(
            "place.network", loaded, modules, registries, tenant, written.append,
            query=query, profile_id="desk.profile", options_on=("place.network",),
            settings=governor,
        )
    assert written == []
    assert foreign.value.problem.code == "not_own_profile"
    assert "desk.profile" in foreign.value.problem.message.en
    assert foreign.value.problem.message.ar

    applied: list[str] = []
    with pytest.raises(ProfileRefused) as inherited:
        apply_profile(
            loaded["place.child"], loaded, modules, registries, tenant, applied.append,
        )
    assert applied == []
    assert inherited.value.problem.code == "missing_input"
    assert "tenancy.contact.email" in inherited.value.problem.message.en

    with pytest.raises(ProfileRefused) as skipped:
        add_module(
            "place.network", loaded, modules, registries, tenant, written.append,
            query=query, profile_id="place.child", options_on=("place.network",),
            settings=governor,
        )
    assert written == []
    assert skipped.value.problem.code == "missing_input"
    assert "tenancy.contact.email" in skipped.value.problem.message.en
    assert skipped.value.problem.message.ar

    with pytest.raises(ProfileRefused) as unnamed:
        add_module(
            "place.network", loaded, modules, registries, tenant, written.append,
            query=query, options_on=("place.network",), settings=governor,
            supplied={"tenancy.contact.email": "kept@example.com"},
        )
    assert written == []
    assert unnamed.value.problem.code == "not_own_profile"

    add_module(
        "place.network", loaded, modules, registries, tenant, written.append,
        query=query, profile_id="place.child", options_on=("place.network",),
        settings=governor, supplied={"tenancy.contact.email": "kept@example.com"},
    )
    assert "kazsocial_add_module" in written[0]
    assert "tenancy.contact.email" in written[0]
    assert "kept@example.com" in written[0]
    # The installed-module catalogue names every module. The addition itself does not.
    assert "desk.channel" not in written[0].split("::jsonb")[0]
