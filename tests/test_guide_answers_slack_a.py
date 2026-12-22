"""The developer guide's answers to Slack STUCK items 5, 6, 9, 11 and 12 are true.

Each test copies a starter with ``scripts/new_module.py``, runs the real
module check or the real adapter on the copy, shows the wrong choice being
refused, and ties the names it used to the answering part of both guides.
"""

from __future__ import annotations

import asyncio
import importlib
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from kazmax.kernel.errors import NotWired
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.loader import find_builtin, find_plugins
from kazmax.kernel.options import Option
from kazmax.kernel.registry import Declaration, RegistryKind
from kazmax.modules.channels.ports import ChannelPort
from kazmax.modules.security import ports as security
from kazmax.options.gates import stub_problems
from kazmax.options.model import Status
from kazmax.testing.channel import problems as channel_problems
from kazmax.testing.network import problems as network_problems

ROOT = Path(__file__).resolve().parents[1]

_SLACK = security.SignatureScheme(
    signature_header="x-slack-signature",
    timestamp_header="x-slack-request-timestamp",
    message_id_header=None,
    signed="v0:{timestamp}:{body}",
    signature_encoding=security.SignatureEncoding.HEX,
    signature_prefix="v0=",
    secret_encoding=security.SignatureEncoding.TEXT,
    secret_prefix="",
)
_SECRET = "made-up-secret"
_BODY = b'{"id": "made-up-1"}'
_NOW = 1_700_000_000


class _Entry:
    def __init__(self, name: str, value: str) -> None:
        self.name = name
        self.value = value


class _Http:
    def __init__(self) -> None:
        self.calls: list[object] = []

    async def request(self, ctx: object, request: object) -> object:
        del ctx
        self.calls.append(request)
        return request


class _Copy:
    """One copied starter, loaded as an installed module."""

    def __init__(self, root: Path, kind: str, name: str) -> None:
        into = root / name
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "new_module.py"), kind, name,
             "--title-ar", "نهر", "--into", str(into)],
            check=True, capture_output=True,
        )
        self.package = f"kazmax_{name}_{kind}"
        self.id = f"{name}ch.channel" if kind == "channel" else f"{name}.network"
        sys.path.insert(0, str(into))
        importlib.invalidate_caches()
        found = find_plugins([_Entry(self.id, self.package)])
        self.module = found[0]
        self.installed = tuple(find_builtin()) + found
        self.path = str(into)

    def part(self, name: str):
        return importlib.import_module(f"{self.package}.{name}")

    def problems(self) -> list[str]:
        check = channel_problems if self.id.endswith(".channel") else network_problems
        return check(self.module, self.installed)

    def drop(self) -> None:
        sys.path.remove(self.path)
        for name in [m for m in sys.modules if m.split(".")[0] == self.package]:
            del sys.modules[name]


@pytest.fixture(scope="module")
def channel(tmp_path_factory: pytest.TempPathFactory):
    copy = _Copy(tmp_path_factory.mktemp("ch"), "channel", "slackproof")
    yield copy
    copy.drop()


@pytest.fixture(scope="module")
def network(tmp_path_factory: pytest.TempPathFactory):
    copy = _Copy(tmp_path_factory.mktemp("net"), "network", "slackproofnet")
    yield copy
    copy.drop()


def _adapter(channel: _Copy) -> type:
    module = channel.part("adapters.channel")
    return next(
        cls for cls in vars(module).values()
        if isinstance(cls, type) and cls is not ChannelPort and issubclass(cls, ChannelPort)
        and cls.__module__ == module.__name__
    )


def _sections(start: str, end: str) -> dict[str, str]:
    """The text between two headings, by number, in each guide."""
    out = {}
    for language, name in (("en", "10-developer-guide.md"), ("ar", "10-developer-guide.ar.md")):
        text = (ROOT / "docs" / name).read_text(encoding="utf-8")
        first = text.index(f"\n{start}")
        out[language] = text[first:text.index(f"\n{end}", first + 1)]
    return out


def _row(section: str, first_cell: str) -> str:
    return next(line for line in section.splitlines() if line.startswith(f"| `{first_cell}` |"))


def test_slack_5_floor_and_network_id_rows_are_for_networks_only(
    channel: _Copy, network: _Copy, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A clean channel has neither; a network needs both; a channel may declare neither."""
    assert channel.problems() == []
    kinds = network.part("kinds")
    with monkeypatch.context() as patch:
        patch.setattr(kinds, "FLOORS", ())
        patch.setattr(kinds, "NETWORKS", ())
        found = "\n".join(network.problems())
    assert "no floors" in found and "no network id" in found, found

    declared = Declaration("slackproofch.extra", Bilingual("Extra", "إضافي"), "A rule.")
    for kind, message in (
        (RegistryKind.FLOORS, "a staff channel declares a floor"),
        (RegistryKind.NETWORKS, "a staff channel declares a network id"),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(channel.part("kinds"), kind.name, (declared,), raising=False)
            assert any(message in item for item in channel.problems()), message

    staff = {"en": "A staff channel declares none.", "ar": "قناة الموظفين لا تعلن"}
    for language, text in _sections("## 4.", "## 5.").items():
        for cell, kind in (("no floors", RegistryKind.FLOORS),
                           ("no network id", RegistryKind.NETWORKS)):
            row = _row(text, cell)
            assert f"`{kind.name}`" in row and staff[language] in row, (language, row)


def test_slack_6_a_stub_send_card_raises_before_any_http(
    channel: _Copy, monkeypatch: pytest.MonkeyPatch,
) -> None:
    cls = _adapter(channel)
    http = _Http()
    with pytest.raises(NotWired) as caught:
        asyncio.run(cls({"http": http}).send_card(None, None, "chat", None))
    assert caught.value.option_id == channel.id
    assert http.calls == []

    async def send_card(self, ctx, connection, chat_id, card):
        del connection, chat_id, card
        await self.config["http"].request(ctx, "made-up")
        self._not_wired()

    monkeypatch.setattr(cls, "send_card", send_card)
    found = channel.problems()
    assert any("send_card: sent before raising NotWired" in item for item in found), found

    for language, text in _sections("## 5.", "## 6.").items():
        for name in (ChannelPort.send_card.__name__, NotWired.__name__,
                     security.HttpClientPort.__name__):
            assert f"`{name}`" in text, (language, name)


def test_slack_9_a_missing_or_blank_header_is_false_and_never_not_wired(
    channel: _Copy, monkeypatch: pytest.MonkeyPatch,
) -> None:
    cls = _adapter(channel)

    class Unread(dict):
        def __getitem__(self, key):
            raise AssertionError("the channel starter read a header")

        get = __contains__ = items = __iter__ = __getitem__

    for headers in ({}, {"x-slack-signature": ""}, {"x-slack-signature": "  "}, Unread()):
        assert asyncio.run(cls().verify_webhook(headers, _BODY, _SECRET)) is False

    async def verify_webhook(self, headers, body, secret):
        del body, secret
        if "x-slack-signature" not in headers:
            self._not_wired()
        return False

    monkeypatch.setattr(cls, "verify_webhook", verify_webhook)
    found = channel.problems()
    assert any("verify_webhook: a pure method raised NotWired" in item for item in found), found

    name = ChannelPort.verify_webhook.__name__
    for language, text in _sections("## 3.", "## 4.").items():
        assert "`secret`" in text and f"`{name}`" in text, language
    for language, text in _sections("## 5.", "## 6.").items():
        assert f"`{name}`" in text and f"`{NotWired.__name__}`" in text, language


def _verifier(tolerance_s: int):
    """The method a developer writes for Slack, on the security module's verifier."""
    async def verify_webhook(self, headers, body, secret):
        return security.verify_signed_request(
            _SLACK, secret, headers, body,
            now=self.config.get("now", _NOW), tolerance_s=tolerance_s,
        )

    return verify_webhook


def _signed(at: int = _NOW) -> dict[str, str]:
    return security.sign_request_headers(
        _SLACK, _SECRET, _BODY, message_id="",
        timestamp=datetime.fromtimestamp(at, timezone.utc),
    )


def test_slack_11_a_correct_signature_is_accepted_and_the_check_allows_it(
    channel: _Copy, monkeypatch: pytest.MonkeyPatch,
) -> None:
    cls = _adapter(channel)
    monkeypatch.setattr(cls, "verify_webhook", _verifier(300))
    adapter = cls()
    assert asyncio.run(adapter.verify_webhook(_signed(), _BODY, _SECRET)) is True
    assert asyncio.run(adapter.verify_webhook(_signed(), _BODY + b" ", _SECRET)) is False
    assert channel.problems() == []

    async def accepts_all(self, headers, body, secret):
        del headers, body, secret
        return True

    monkeypatch.setattr(cls, "verify_webhook", accepts_all)
    found = channel.problems()
    assert any("accepted an empty webhook" in item for item in found), found
    assert any("accepted a webhook that was not signed" in item for item in found), found

    for language, text in _sections("## 5.", "## 6.").items():
        for name in (security.verify_signed_request.__name__,
                     ChannelPort.verify_webhook.__name__):
            assert name in text, (language, name)


def test_slack_12_a_stale_timestamp_returns_false(
    channel: _Copy, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """False, not NotWired; a wired verifier that accepts a stale clock is refused."""
    cls = _adapter(channel)
    old = _signed(_NOW - int(timedelta(hours=1).total_seconds()))
    monkeypatch.setattr(cls, "verify_webhook", _verifier(300))
    assert asyncio.run(cls().verify_webhook(old, _BODY, _SECRET)) is False

    monkeypatch.setattr(channel.part("fixtures"), "SIGNED_WEBHOOK", {
        "secret": _SECRET, "wrong_secret": "made-up-other", "body": _BODY,
        "timestamp": str(_NOW), "headers": _signed(),
    })
    title = Bilingual("Webhook", "خطاف")
    anchor = f"py:{cls.__module__}:{cls.__qualname__}"
    options = {
        channel.id: Option(channel.id, channel.id, title, anchor),
        "slackproofch.webhook": Option(
            "slackproofch.webhook", channel.id, title,
            f"{anchor}.verify_webhook", status=Status.WIRED,
        ),
    }

    def webhook_problems() -> list[str]:
        return [item for item in stub_problems([cls], options) if "verify_webhook" in item]

    assert webhook_problems() == []
    monkeypatch.setattr(cls, "verify_webhook", _verifier(10**9))
    found = webhook_problems()
    assert any("accepted a stale webhook" in item for item in found), found

    stale = {"en": "stale timestamp", "ar": "طابع زمني قديم"}
    for language, text in _sections("## 3.", "## 4.").items():
        row = _row(text, ChannelPort.verify_webhook.__name__)
        assert f"`{False}`" in row and stale[language] in row, (language, row)
