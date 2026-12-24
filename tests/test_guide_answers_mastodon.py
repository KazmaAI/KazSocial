"""The guide's answers to the Mastodon builder are true.

Items 3, 4, 8, 12, 14 and 23 of ``examples/mastodon/STUCK.md``. Each test runs
the network starter or the module check, then finds the identifier the answer
depends on in the answering paragraph of both guides. No database, no network.
"""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import re
import socket
from dataclasses import fields, replace
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pytest

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status
from kazsocial.options.gates import stub_problems

ROOT = Path(__file__).resolve().parents[1]
_GUIDES = {
    "en": ROOT / "docs" / "10-developer-guide.md",
    "ar": ROOT / "docs" / "10-developer-guide.ar.md",
}


@pytest.fixture
def starter(monkeypatch: pytest.MonkeyPatch):
    """The network starter's adapter and its options, as a developer has them."""
    monkeypatch.syspath_prepend(str(ROOT / "templates" / "network"))
    from kazsocial_place_network.adapters.network import PlaceNetwork
    from kazsocial_place_network.options import OPTIONS

    return PlaceNetwork, {option.id: option for option in OPTIONS}


def _tied(headings: dict[str, str], *needles: str) -> None:
    """Every needle is in the answering paragraph of each guide."""
    for language, path in _GUIDES.items():
        text = path.read_text(encoding="utf-8")
        start = text.index(f"**{headings[language]}")
        paragraph = " ".join(text[start:].split("\n\n", 1)[0].split())
        for needle in needles:
            assert needle in paragraph, (language, needle)


def _method_option(cls: type, name: str, status: Status) -> Option:
    anchor = f"py:{cls.__module__}:{cls.__qualname__}.{name}"
    return Option(f"place.{name}", "place.network", B("One method", "طريقة واحدة"),
                  anchor, status=status)


def test_not_wired_carries_the_class_option_id(starter, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mastodon 3: the class's option_id, even when the method has its own option."""
    cls, options = starter
    own = _method_option(cls, "fetch_new", Status.STUB)
    options = {**options, own.id: own}
    with pytest.raises(NotWired) as raised:
        asyncio.run(cls().fetch_new(None, None, None))
    assert raised.value.option_id == cls.option_id != own.id
    assert stub_problems([cls], options) == []

    async def fetch_new(self, ctx, account_id, cursor):
        raise NotWired(own.id)

    monkeypatch.setattr(cls, "fetch_new", fetch_new)
    found = stub_problems([cls], options)
    assert any(f"fetch_new: raised NotWired({own.id})" in item for item in found), found
    _tied(
        {"en": "The option id on `NotWired`.", "ar": "معرّف الخيار في `NotWired`."},
        f"`{next(n for n in Adapter.__annotations__ if n == 'option_id')}`",
        f"`self.{Adapter._not_wired.__name__}()`",
    )


def test_accept_challenge_and_receive_answer_and_never_raise_not_wired(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 4: None and () with nothing to say. The check refuses NotWired."""
    cls, options = starter
    challenge = asyncio.run(cls().accept_challenge({}))
    received = asyncio.run(cls().receive({}, b""))
    assert challenge is None and received == ()
    assert stub_problems([cls], options) == []
    for name in ("accept_challenge", "receive"):
        async def unwired(self, *args):
            self._not_wired()

        unwired.__signature__ = inspect.signature(getattr(cls, name))
        with monkeypatch.context() as patch:
            patch.setattr(cls, name, unwired)
            found = stub_problems([cls], options)
        assert any(f"{name}: a pure method raised NotWired" in item for item in found), found
        _tied(
            {"en": "`accept_challenge` and `receive`.", "ar": "`accept_challenge` و `receive`."},
            f"`{name}`",
        )
    _tied(
        {"en": "`accept_challenge` and `receive`.", "ar": "`accept_challenge` و `receive`."},
        f"`{challenge!r}`", f"`{received!r}`", f"`{NotWired.__name__}`",
    )


def test_the_token_reference_reaches_the_vault_through_the_composition_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 8: no token on the account; the composition passes store and client."""
    from kazsocial import composition
    from kazsocial.modules.conversations.ports import ConnectedAccount
    from kazsocial.modules.security.ports import (
        HttpClientPort, OutboundResponse, SecretStorePort, SecretValue, parse_secret_uri,
    )

    # An account holds two references, both for its webhook and by design: the
    # signing secret and the challenge's secret (conversations 0016 and 0026).
    # An access token is still nowhere on it.
    held = [
        item.name for item in fields(ConnectedAccount)
        if item.name not in ("webhook_secret_ref", "webhook_challenge_ref")
    ]
    assert not [name for name in held if re.search("token|secret|credential|ref", name)], held

    seen: dict[str, object] = {}

    class Stop(Exception):
        pass

    def capture(modules, registries, config):
        seen.update(config)
        raise Stop

    store, http = object(), object()
    monkeypatch.setattr(composition, "build_registry", capture)
    with pytest.raises(Stop):
        composition.build_runtime(composition.RuntimeNeeds(
            database=object(), registries=object(), modules=(), secrets=store,
            models=object(), http=http,
        ))
    store_key = next(key for key, value in seen.items() if value is store)
    http_key = next(key for key, value in seen.items() if value is http)

    # The store resolves; only the value reveals.
    assert inspect.iscoroutinefunction(SecretStorePort.resolve)
    assert not hasattr(SecretStorePort, "reveal")
    reference = f"secret://{uuid4()}"
    ref = parse_secret_uri(reference)
    assert ref.uri() == reference
    value = SecretValue("made-up-token")
    assert value.reveal() == "made-up-token" and "made-up-token" not in repr(value)
    assert OutboundResponse.__name__ and hasattr(HttpClientPort, "request")
    _tied(
        {"en": "The access token's reference.", "ar": "مرجع رمز الوصول."},
        f"`{reference.split('//')[0]}//<uuid>`", f"`{SecretStorePort.__name__}`",
        f"`{HttpClientPort.__name__}`", f"`{store_key}`", f"`{http_key}`",
        f"`await store.{SecretStorePort.resolve.__name__}(ctx, ref)`",
        f"`{SecretValue.reveal.__name__}`",
    )
    # Its own table is read through the database, under this key.
    database = object()
    seen.clear()
    with pytest.raises(Stop):
        composition.build_runtime(composition.RuntimeNeeds(
            database=database, registries=object(), modules=(), secrets=store,
            models=object(), http=http,
        ))
    database_key = next(key for key, value in seen.items() if value is database)
    from kazsocial.modules.storage.ports import DatabasePort

    _tied(
        {"en": "The access token's reference.", "ar": "مرجع رمز الوصول."},
        f"`{database_key}`", f"`{DatabasePort.__name__}`",
    )


def test_the_connect_methods_may_be_wired_once_their_parameters_are_known(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 12, the gate and not a ban. Reading the page first is advice."""
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectStart, NetworkId,
    )

    cls, options = starter
    names = ("start_connect", "finish_connect")
    for name in names:
        with pytest.raises(NotWired):
            asyncio.run(getattr(cls(), name)(None, None, None))

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        return ConnectStart("https://example.invalid/oauth/authorize", "made-up",
                            datetime.now(timezone.utc))

    async def finish_connect(self, ctx, state, code):
        return ConnectedAccount(
            id=uuid4(), workspace_id=uuid4(), network=NetworkId(cls.option_id),
            external_id="made-up", handle="made-up", status=AccountStatus.CONNECTED,
            connected_at=datetime.now(timezone.utc),
        )

    monkeypatch.setattr(cls, "start_connect", start_connect)
    monkeypatch.setattr(cls, "finish_connect", finish_connect)
    found = stub_problems([cls], options)
    for name in names:
        assert any(f"{name}: returned instead of raising NotWired" in i for i in found), found
    wired = [_method_option(cls, name, Status.WIRED) for name in names]
    assert stub_problems([cls], {**options, **{o.id: o for o in wired}}) == []
    _tied(
        {"en": "`start_connect` and `finish_connect`.", "ar": "`start_connect` و `finish_connect`."},
        *(f"`{name}`" for name in names), f"`{NotWired.__name__}`",
    )


def test_the_simulator_and_adapter_open_no_socket_and_loopback_needs_allow_private(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 14: "on 127.0.0.1" is a request URL, not a listener."""
    from kazsocial.modules.security.adapters.http import PinnedHttpClient
    from kazsocial.modules.security.ports import OutboundRequest
    from kazsocial_place_network import http_call, simulator

    cls, _options = starter
    assert not issubclass(simulator.PlaceSimulator, Adapter)
    sent: list[OutboundRequest] = []

    class Http:
        async def request(self, ctx, request):
            sent.append(request)

    opened: list[str] = []

    def refuse(name):
        def call(*args, **kwargs):
            opened.append(name)
            raise AssertionError(f"socket.{name}")
        return call

    async def drive() -> None:
        sim = simulator.PlaceSimulator()
        sim.inject("made up")
        sim.fetch()
        sim.publish("made up")
        adapter = cls({"http": Http()})
        for name in sorted(n for n in dir(cls) if not n.startswith("_")):
            method = getattr(adapter, name)
            if inspect.iscoroutinefunction(method):
                try:
                    await method(*[None] * len(inspect.signature(method).parameters))
                except NotWired:
                    pass
        await http_call.post_json(None, Http(), "https://127.0.0.1/", b"{}")

    loop = asyncio.new_event_loop()  # the loop's own wake-up sockets exist before the patch
    try:
        with monkeypatch.context() as patch:
            for name in ("bind", "listen", "connect", "connect_ex"):
                patch.setattr(socket.socket, name, refuse(name))
            loop.run_until_complete(drive())
        assert opened == []
        request = sent[-1]
        assert request.allow_private is True
        client = PinnedHttpClient()
        named = loop.run_until_complete(client.check_address(request.url, allow_private=True))
        unnamed = loop.run_until_complete(client.check_address(request.url))
        assert named.allowed is True and unnamed.allowed is False
    finally:
        loop.close()
    _tied(
        {"en": "The simulator and 127.0.0.1.", "ar": "المحاكي و 127.0.0.1."},
        urlsplit(request.url).hostname, f"`{OutboundRequest.__name__}`",
        f"`allow_private={request.allow_private}`",
    )


def test_the_copy_replaces_whole_sample_tokens_and_keeps_the_hyphenated_header(
    starter, tmp_path: Path,
) -> None:
    """Mastodon 23: the sample names change; the sample header is left to rename."""
    spec = importlib.util.spec_from_file_location("new_module", ROOT / "scripts" / "new_module.py")
    assert spec is not None and spec.loader is not None
    command = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(command)
    cls, _options = starter
    token = command._SAMPLES["network"]["token"]
    title = command._SAMPLES["network"]["cls"]

    class Headers(dict):
        asked: list[str] = []

        def get(self, key, default=None):
            self.asked.append(key)
            return super().get(key, default)

    asyncio.run(cls().verify_webhook(Headers(), b""))
    (header,) = Headers.asked
    assert token in header and "-" in header

    source = ROOT / "templates" / "network"
    starter_text = "\n".join(
        path.read_text(encoding="utf-8") for path in source.rglob("*.py"))

    dest = tmp_path / "copy"
    command.fill("network", "river", dest, title_ar="نهر")
    copied = "\n".join(
        path.read_text(encoding="utf-8") for path in dest.rglob("*") if path.is_file())
    for sample in (f"{title}Port", f"{title}Network", f"{token}_notes", f"{token}.network"):
        assert sample in starter_text, sample
        assert re.search(rf"(?<![A-Za-z0-9_]){re.escape(sample)}", copied) is None, sample
    for sample in ("RiverPort", "RiverNetwork", "river_notes", "river.network"):
        assert sample in copied, sample
    assert re.search(rf"(?<![A-Za-z0-9_-]){token}(?![A-Za-z0-9_-])", copied) is None
    assert header in copied
    # Whole tokens only: a longer word holding the sample stays, a class that
    # holds it at a word boundary is renamed.
    kept = "replace_all workplace. Placeholder displace_x"
    assert command._rewrite(kept, "network", "river", "river.", "نهر", str(uuid4())) == kept
    assert command._rewrite(
        "SimulatedPlaceNetwork(PlaceNetwork)", "network", "river", "river.", "نهر", str(uuid4()),
    ) == "SimulatedRiverNetwork(RiverNetwork)"
    assert "SimulatedRiverNetwork" in copied and "SimulatedPlaceNetwork" not in copied
    assert command._rewrite("SimulatedDeskChannel replacedesk_x", "channel", "river",
                            "riverch.", "نهر", str(uuid4())) == "SimulatedRiverChannel replacedesk_x"
    assert command._rewrite(f"https://{token}/api/{token}", "network", "river",
                            "river.", "نهر", str(uuid4())) == "https://river/api/river"
    _tied(
        {"en": "The sample header and the copy command.", "ar": "رأس العينة وأمر النسخ."},
        f"`{title}Port`", f"`{title}`", f"`{token}_`", f"`{token}.`", f"`{token}`", f"`{header}`",
        "`replace_all`", "`workplace.`",
    )


# -- Mastodon 2 and 11 ---------------------------------------------------------


def test_a_polling_network_is_not_asked_for_a_signed_webhook(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 5: ask for SIGNED_WEBHOOK only when intake is a webhook.

    A polling verifier that can still answer true is refused, not excused.
    """
    cls, options = starter
    wired = {
        **options,
        cls.option_id: replace(options[cls.option_id], status=Status.WIRED),
    }
    found = stub_problems([cls], wired)
    assert not any("no signed webhook fixture" in item for item in found), found

    async def verify_webhook(self, headers, body):
        del self, body
        if isinstance(headers, dict) and headers.get("x-place-secret") == "real-secret":
            return True
        return False

    monkeypatch.setattr(cls, "verify_webhook", verify_webhook)
    found = stub_problems([cls], wired)
    assert not any("no signed webhook fixture" in item for item in found), found
    assert any("polling" in item and "webhook" in item for item in found), found

    from kazsocial_place_network import kinds

    from kazsocial_place_network import fixtures

    monkeypatch.setattr(kinds, "INTAKE", "webhook")
    monkeypatch.delattr(fixtures, "SIGNED_WEBHOOK")  # the starter ships an example
    found = stub_problems([cls], wired)
    assert any("no signed webhook fixture" in item for item in found), found


def test_the_check_calls_a_stub_with_realistic_arguments(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 2: not empty arguments, so a guard on None hides nothing."""
    cls, options = starter
    seen: list[tuple] = []

    async def fetch_new(self, ctx, account_id, cursor):
        seen.append((ctx, account_id, cursor))
        self._not_wired()

    monkeypatch.setattr(cls, "fetch_new", fetch_new)
    assert stub_problems([cls], options) == []
    assert seen and all(value not in (None, "") for value in seen[0])
    for language, word in (("en", "with realistic arguments"), ("ar", "بوسائط واقعية")):
        assert word in " ".join(_GUIDES[language].read_text(encoding="utf-8").split()), language


def test_a_profile_that_leaves_its_bound_action_off_names_the_action_and_the_option(
    starter,
) -> None:
    """Mastodon 11: the refusal names the action and the option, in both languages."""
    from types import SimpleNamespace

    from kazsocial.kernel.registry import Registered, Registries, RegistryKind
    from kazsocial.modules.profiles.ports import Profile
    from kazsocial.testing.profiles import off_bound_actions

    _cls, options = starter
    entries = [
        Registered(RegistryKind.OPTIONS, opt.id, "place.network", opt)
        for opt in options.values()
    ]
    reply = Option(
        "conversations.approval.reply", "conversations",
        B("Reply", "رد"), "py:kazsocial.modules.conversations.kinds:ACTION_KINDS",
        action="conversations.reply",
    )
    entries.append(Registered(RegistryKind.OPTIONS, reply.id, "conversations", reply))
    registries = Registries(tuple(entries))
    profile = Profile(
        "place.profile", B("Place", "مكان"), "1", "",
        ("place.network",),
        ("place.network", "place.publish", "place.reply"),
        (), (), (), (),
    )
    module = SimpleNamespace(id="place.network", package="kazsocial_place_network")
    found = off_bound_actions(module, profile, {profile.id: profile}, registries)
    assert len(found) == 1, found
    item = found[0]
    for text in (str(item), item.ar, item.do_en, item.do_ar):
        assert "conversations.reply" in text, text
        assert "conversations.approval.reply" in text, text


def test_the_starter_profile_turns_on_every_bound_action_and_an_off_one_is_refused(
    starter,
) -> None:
    """Mastodon 11: the option that gates each bound public action is on."""
    from types import SimpleNamespace

    from kazsocial.kernel.loader import find_builtin, find_plugins
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.conversations.ports import AccountStatus, ProposedAction
    from kazsocial.modules.governor.services.decide import Governor
    from kazsocial.modules.profiles.ports import option_for_action
    from kazsocial.modules.profiles.services.profiles import load_registered

    found = find_plugins([SimpleNamespace(name="place.network", value="kazsocial_place_network")])
    installed = (*find_builtin(), *found)
    registries = registries_at_start(installed)
    profile = load_registered(installed)["place.profile"]
    from kazsocial_place_network import kinds

    public = {item.id for item in kinds.PUBLIC_ACTIONS} | {"conversations.reply"}
    bound = [action for action, _method, _role in kinds.ACTION_METHODS if action in public]
    assert "conversations.reply" in bound
    for action in bound:
        assert option_for_action(registries, action) in profile.options_on, action

    off = option_for_action(registries, "conversations.reply")

    class Session:
        async def fetch_value(self, sql, args=()):
            return not (sql.startswith("select kazsocial_option_enabled") and args[1] == off)

    class Database:
        async def transaction(self, ctx, work):
            return await work(Session())

    class People:
        async def get_account(self, ctx, account_id):
            return SimpleNamespace(network="place.network", status=AccountStatus.CONNECTED)

    governor = Governor.__new__(Governor)
    governor._people = People()
    governor._registries = registries
    governor._database = Database()
    ctx = SimpleNamespace(tenant_id=uuid4())
    refused = asyncio.run(governor.check_feature(ctx, ProposedAction("conversations.reply", uuid4())))
    assert refused is not None and refused.reason.en == "The action is switched off."
    assert asyncio.run(
        governor.check_feature(ctx, ProposedAction("place.publish", uuid4()))) is None
    for language in _GUIDES:
        flat = " ".join(_GUIDES[language].read_text(encoding="utf-8").split())
        for name in (off, "conversations.approval.send_private"):
            assert f"`{name}`" in flat, (language, name)
