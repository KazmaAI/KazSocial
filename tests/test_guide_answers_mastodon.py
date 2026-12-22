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

from kazmax.kernel.base import Adapter
from kazmax.kernel.errors import NotWired
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status
from kazmax.options.gates import stub_problems

ROOT = Path(__file__).resolve().parents[1]
_GUIDES = {
    "en": ROOT / "docs" / "10-developer-guide.md",
    "ar": ROOT / "docs" / "10-developer-guide.ar.md",
}


@pytest.fixture
def starter(monkeypatch: pytest.MonkeyPatch):
    """The network starter's adapter and its options, as a developer has them."""
    monkeypatch.syspath_prepend(str(ROOT / "templates" / "network"))
    from kazmax_place_network.adapters.network import PlaceNetwork
    from kazmax_place_network.options import OPTIONS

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
    from kazmax import composition
    from kazmax.modules.conversations.ports import ConnectedAccount
    from kazmax.modules.security.ports import (
        HttpClientPort, OutboundResponse, SecretStorePort, SecretValue, parse_secret_uri,
    )

    held = [item.name for item in fields(ConnectedAccount)]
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


def test_the_connect_methods_may_be_wired_once_their_parameters_are_known(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mastodon 12, the gate and not a ban. Reading the page first is advice."""
    from kazmax.modules.conversations.ports import (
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
    from kazmax.modules.security.adapters.http import PinnedHttpClient
    from kazmax.modules.security.ports import OutboundRequest
    from kazmax_place_network import http_call, simulator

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
    # The command replaces "place_" and "place." even inside a longer word.
    # "Whole tokens" holds because the starter has no such word.
    assert re.findall(rf"[A-Za-z0-9]{token}[_.]", starter_text) == []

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
    assert command._rewrite(f"https://{token}/api/{token}", "network", "river",
                            "river.", "نهر", str(uuid4())) == "https://river/api/river"
    _tied(
        {"en": "The sample header and the copy command.", "ar": "رأس العينة وأمر النسخ."},
        f"`{title}Port`", f"`{title}`", f"`{token}_`", f"`{token}.`", f"`{token}`", f"`{header}`",
    )
