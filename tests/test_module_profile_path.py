"""A new module's profile must run its own declared path, and the check says when it cannot.

A copy of the network starter, with made-up words only.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "quill"
PACKAGE = f"kazsocial_{NAME}_network"


@pytest.fixture(scope="module")
def starter(tmp_path_factory):
    """One copied network starter, loaded as an installed module."""
    from kazsocial.kernel.loader import find_builtin, find_plugins

    dest = tmp_path_factory.mktemp("path") / "module"
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), "network", NAME,
         "--title-ar", "ريشة", "--into", str(dest)],
        capture_output=True, check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    sys.path.insert(0, str(dest))
    importlib.invalidate_caches()
    entry = SimpleNamespace(name=f"{NAME}.network", value=PACKAGE)
    found = find_plugins([entry])
    yield SimpleNamespace(
        dest=dest, module=found[0], installed=tuple(find_builtin()) + found,
        profile=dest / PACKAGE / "profiles" / f"{NAME}.profile.toml",
    )
    sys.path.remove(str(dest))
    for key in list(sys.modules):
        if key == PACKAGE or key.startswith(PACKAGE + "."):
            del sys.modules[key]


def _problems(starter, circuit: str | None) -> list:
    """The profile report, with the starter's circuit mode replaced by *circuit*."""
    from kazsocial.testing.profiles import profile_problems

    original = starter.profile.read_text(encoding="utf-8")
    try:
        if circuit is not None:
            changed, count = re.subn(
                r'("governor\.circuit\.default" = )"\w+"', rf'\g<1>"{circuit}"', original)
            assert count == 1
            starter.profile.write_text(changed, encoding="utf-8")
        return list(profile_problems(starter.module, starter.installed))
    finally:
        starter.profile.write_text(original, encoding="utf-8")


def test_the_network_starter_opens_its_circuit_and_a_person_still_approves(starter) -> None:
    text = starter.profile.read_text(encoding="utf-8")
    assert '"governor.circuit.default" = "open"' in text
    assert '"governor.public_approval" = "required"' in text
    assert _problems(starter, None) == []


@pytest.mark.parametrize("circuit", ["closed", "allowlist"])
def test_a_profile_that_admits_no_author_is_refused_and_names_the_setting(
    starter, circuit: str,
) -> None:
    found = _problems(starter, circuit)
    assert len(found) == 1, found
    item = found[0]
    assert item.code == "circuit_admits_nobody"
    for text in (str(item), item.ar, item.do_en, item.do_ar):
        assert "governor.circuit.default" in text, text
    for text in (str(item), item.ar):
        assert circuit in text and f"{NAME}.profile" in text and "conversations.reply" in text


def _built(module_config):
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.runtime.services.registry import build_registry

    modules = find_modules()
    return build_registry(
        modules, registries_at_start(modules), {"http": "shared", "base_url": "shared-url"},
        module_config=module_config,
    )


def test_each_adapter_gets_its_own_configuration_and_no_other() -> None:
    registry = _built({
        "channel.telegram": {"base_url": "https://chat.example", "secret": "made-up-one"},
        "x.network": {"secret": "made-up-two", "api": "made-up-api"},
    })
    chat = registry.channel("channel.telegram").config
    network = registry.network("x.network").config
    assert chat["base_url"] == "https://chat.example" and chat["secret"] == "made-up-one"
    assert "api" not in chat
    assert network["secret"] == "made-up-two" and network["base_url"] == "shared-url"
    assert chat["http"] == network["http"] == "shared"
    other = registry.channel("channel.discord").config
    assert "secret" not in other and "api" not in other and other["base_url"] == "shared-url"


def test_a_module_id_configures_every_adapter_of_that_module_and_the_adapter_id_wins() -> None:
    registry = _built({
        "channels": {"timeout_s": 5, "base_url": "module-url"},
        "channel.telegram": {"base_url": "adapter-url"},
    })
    assert registry.channel("channel.telegram").config["base_url"] == "adapter-url"
    assert registry.channel("channel.telegram").config["timeout_s"] == 5
    assert registry.channel("channel.discord").config["base_url"] == "module-url"
    assert "timeout_s" not in registry.network("x.network").config


@pytest.mark.parametrize("wrong", [
    {"made.up": {"base_url": "x"}},
    {"x.network": {"settings": object()}},
])
def test_a_configuration_that_reaches_nothing_or_replaces_the_settings_is_refused(wrong) -> None:
    from kazsocial.kernel.errors import ConfigError

    with pytest.raises(ConfigError) as caught:
        _built(wrong)
    assert next(iter(wrong)) in str(caught.value)


def test_build_runtime_takes_the_same_configuration_and_refuses_it_with_a_registry() -> None:
    from kazsocial.composition import RuntimeNeeds, build_runtime
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start

    modules = find_modules()
    needs = dict(
        database=object(), registries=registries_at_start(modules), modules=modules,
        models=object(), secrets=object(), http=object(),
        module_config={"channel.telegram": {"base_url": "https://chat.example"}},
    )
    runtime = build_runtime(RuntimeNeeds(**needs))
    assert runtime.registry.channel("channel.telegram").config["base_url"] == "https://chat.example"
    with pytest.raises(ConfigError):
        build_runtime(RuntimeNeeds(**needs, registry=runtime.registry))


def test_add_module_refuses_a_profile_the_database_would_refuse() -> None:
    """``channels`` ships no profile, so naming one is refused before any write."""
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import (
        ProfileRefused, add_module, load_registered,
    )

    modules = find_modules()
    written: list[str] = []
    with pytest.raises(ProfileRefused) as caught:
        add_module(
            "channels", load_registered(modules), modules, registries_at_start(modules),
            "00000000-0000-7000-8000-0000000000a1", written.append,
            query=lambda sql: "[]", profile_id="profiles.company",
        )
    assert caught.value.problem.code == "not_own_profile"
    assert written == []


def test_a_call_that_never_completes_names_the_file_and_the_method(tmp_path: Path) -> None:
    from kazsocial.testing.network import problems as network_problems
    from test_outside_conformance import (
        _PORT_FETCH, _actions, _bodies, _load, _network, _wire_methods,
    )

    package = "kx_path_never_done"
    _network(tmp_path, package)
    _wire_methods(tmp_path, package, ("fetch_new", "reply"))
    _actions(tmp_path, package)
    _bodies(tmp_path, package, _PORT_FETCH,
            "        from uuid import uuid4\n"
            "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
            "        return EffectResult(Outcome.REFUSED, uuid4())\n")
    module, installed = _load(tmp_path, package, "sample.network")
    found = [item for item in network_problems(module, installed)
             if "does not complete" in item]
    assert found
    for item in found:
        assert item.code == "does_not_complete_against_its_own_simulator"
        assert f"{package}/adapters/network.py" in item, item
        assert ".reply" in item, item


@pytest.mark.parametrize("guide", ["docs/10-developer-guide.md", "docs/10-developer-guide.ar.md"])
def test_each_guide_prints_the_names_the_check_uses(guide: str) -> None:
    """A developer with only the guide finds every name the check asks for."""
    from kazsocial.testing.binding import _config

    text = (ROOT / guide).read_text(encoding="utf-8")
    for name in (
        "`for_check`", "`PRIVATE_ACTIONS`", "`SIGNED_WEBHOOK`", "`reveal_connection(ref)`",
        "templates/network/kazsocial_place_network/fixtures.py",
    ):
        assert name in text, name
    for key in [*_config(), "settings"]:
        assert f"`{key}`" in text, key


def test_the_network_starter_shows_a_signed_webhook(starter) -> None:
    fixtures = importlib.import_module(f"{PACKAGE}.fixtures").SIGNED_WEBHOOK
    assert fixtures["secret"] and fixtures["body"] and fixtures["headers"]


def _webhook_report(starter, monkeypatch, *, sign: bool) -> list:
    """The stub check of a wired webhook starter whose receive trips on a bad body."""
    import hashlib
    import hmac
    import json
    from dataclasses import replace

    from kazsocial.kernel.options import Status
    from kazsocial.modules.conversations.ports import webhook_secret
    from kazsocial.options.gates import stub_problems
    from kazsocial.testing.permits import _permit_for_check

    adapter = importlib.import_module(f"{PACKAGE}.adapters.network")
    fixtures = importlib.import_module(f"{PACKAGE}.fixtures")
    kinds = importlib.import_module(f"{PACKAGE}.kinds")
    options = importlib.import_module(f"{PACKAGE}.options").OPTIONS
    cls = adapter.QuillNetwork
    wired = {item.id: item for item in options}
    wired[cls.option_id] = replace(wired[cls.option_id], status=Status.WIRED)

    async def verify_webhook(self, headers, body):
        secret, when = webhook_secret(self.config), headers.get("x-place-timestamp", "")
        expected = hmac.new(secret.encode(), when.encode() + b"." + body, hashlib.sha256)
        fresh = abs(int(self.config.get("now", 0)) - int(when or 0)) < 300
        given = headers.get("x-place-signature", "")
        return bool(secret) and fresh and hmac.compare_digest(expected.hexdigest(), given)

    async def receive(self, headers, body):
        return (json.loads(body)["id"],)  # raises whatever a bad body raises

    monkeypatch.setattr(kinds, "INTAKE", "webhook")
    monkeypatch.setattr(cls, "verify_webhook", verify_webhook)
    monkeypatch.setattr(cls, "receive", receive)
    if not sign:
        monkeypatch.delattr(fixtures, "sign")
    return stub_problems([cls], wired, _permit_for_check)


def test_the_check_signs_malformed_bodies_and_so_reaches_receive(starter, monkeypatch) -> None:
    found = _webhook_report(starter, monkeypatch, sign=True)
    codes = {getattr(item, "code", "") for item in found}
    assert "webhook_arbitrary" in codes, found
    assert "no_webhook_signer" not in codes


def test_a_wired_webhook_network_must_say_how_to_sign_a_body(starter, monkeypatch) -> None:
    found = _webhook_report(starter, monkeypatch, sign=False)
    missing = [item for item in found if getattr(item, "code", "") == "no_webhook_signer"]
    assert len(missing) == 1 and "fixtures.sign" in missing[0], found
    assert "fixtures.sign" in missing[0].do_en and "fixtures.sign" in missing[0].do_ar


def test_every_webhook_report_carries_a_code() -> None:
    import asyncio

    from kazsocial.options.gates import hostile_webhook_problems

    class Careless:
        async def verify_webhook(self, headers, body):
            return True

        async def receive(self, headers, body):
            return ("made-up",)

    loop = asyncio.new_event_loop()
    try:
        found = hostile_webhook_problems(
            loop, Careless().verify_webhook, Careless().receive, "x",
            sign=lambda body: {"x-signature": "made-up"})
    finally:
        loop.close()
    codes = {getattr(item, "code", "") for item in found}
    assert codes == {"accepted_a_hostile_webhook", "parsed_a_malformed_signed_body"}, found


def test_the_starter_signs_its_own_fixture(starter) -> None:
    fixtures = importlib.import_module(f"{PACKAGE}.fixtures")
    assert fixtures.sign(fixtures.SIGNED_WEBHOOK["body"]) == fixtures.SIGNED_WEBHOOK["headers"]
