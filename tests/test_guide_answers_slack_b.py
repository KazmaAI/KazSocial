"""Both developer guides tell a staff-channel builder the truth: Slack 15, 18, 22, 23.

The items are in examples/slack/STUCK.md. Each test runs the code the answer
is about, then looks for the names that code uses in the answering part of the
English and of the Arabic guide. No socket and no database.
"""

from __future__ import annotations

import asyncio
import dataclasses
import importlib
import inspect
from pathlib import Path
from uuid import uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId
from kazmax.kernel.loader import find_builtin, find_plugins
from kazmax.kernel.registry import Registered, Registries, RegistryKind, registries_at_start
from kazmax.modules.channels.ports import ChannelConnection, ChannelPort
from kazmax.modules.channels.services.desk import ApprovalDesk
from kazmax.modules.profiles.services.profiles import (
    ProfileRefused,
    apply_profile,
    load_profile,
    load_registered,
    setting_refusal,
)
from kazmax.modules.security.ports import SecretValue
from kazmax.testing.channel import problems as channel_problems

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "templates" / "channel"
TENANT = "00000000-0000-7000-8000-000000000010"
GUIDES = tuple(
    (ROOT / "docs" / name).read_text(encoding="utf-8")
    for name in ("10-developer-guide.md", "10-developer-guide.ar.md")
)


def _paragraphs(number: int, *marks: str) -> list[str]:
    """In each guide, the one paragraph of section *number* that holds every mark."""
    found = []
    for text in GUIDES:
        section = text.split(f"\n## {number}. ", 1)[1].split(f"\n## {number + 1}. ", 1)[0]
        hits = [part for part in section.split("\n\n") if all(mark in part for mark in marks)]
        assert len(hits) == 1, (number, marks, len(hits))
        found.append(hits[0])
    return found


class _Entry:
    name = "desk.channel"
    value = "kazmax_desk_channel"


@pytest.fixture
def starter(monkeypatch: pytest.MonkeyPatch):
    """The channel starter as an installed module, beside the built-in modules."""
    monkeypatch.syspath_prepend(str(STARTER))
    (module,) = find_plugins([_Entry()])
    return module, (*find_builtin(), module)


class _Database:
    """An active connection whose module and option are on."""

    async def transaction(self, ctx, work):
        del ctx

        class Session:
            async def fetch_value(self, sql, args=()):
                del args
                return "active" if "from channel_connections" in sql else True

        return await work(Session())


class _Vault:
    def __init__(self, plain: str) -> None:
        self.plain = plain
        self.asked: list[str] = []

    async def resolve(self, ctx, ref):
        del ctx
        self.asked.append(ref.uri())
        return SecretValue(self.plain)


class _Chat:
    """Records what the desk calls, in order."""

    def __init__(self, vault: _Vault) -> None:
        self.config = {"secrets": vault}
        self.calls: list[tuple] = []

    async def verify_webhook(self, headers, body, secret):
        self.calls.append(("verify_webhook", secret))
        return True

    async def parse_webhook(self, headers, body):
        self.calls.append(("parse_webhook",))
        return ()


def _deliver(reference: str, plain: str) -> tuple[_Chat, _Vault]:
    """One webhook through ApprovalDesk.receive."""
    vault = _Vault(plain)
    chat = _Chat(vault)
    registries = Registries((
        Registered(RegistryKind.OPTIONS, "desk.channel", "desk.channel", None),
    ))
    desk = ApprovalDesk(_Database(), chat, None, None, links=object(), registries=registries)
    desk.connection = ChannelConnection(
        id=uuid4(), kind="channel.desk", name="desk", adapter="desk.channel",  # type: ignore[arg-type]
        secret_refs={"webhook_secret": reference},
    )
    ctx = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="slack-b",
    )
    asyncio.run(desk.receive(ctx, {}, b"{}"))
    return chat, vault


def test_slack_15_a_staff_webhook_needs_no_intake(starter) -> None:
    """The desk verifies and parses. It reads no INTAKE and calls no ``receive``."""
    module, installed = starter
    kinds = importlib.import_module(module.package + ".kinds")
    assert not hasattr(kinds, "INTAKE")
    assert channel_problems(module, installed) == []
    assert "receive" not in ChannelPort.__abstractmethods__

    chat, _ = _deliver("secret://00000000-0000-7000-8000-0000000000aa", "made-up")
    called = [call[0] for call in chat.calls]
    assert called == [ChannelPort.verify_webhook.__name__, ChannelPort.parse_webhook.__name__]

    names = ("`INTAKE`", f"`{ApprovalDesk.receive.__qualname__}`")
    for paragraph in _paragraphs(5, *names):
        for name in called:
            assert f"`{name}`" in paragraph, name


def test_slack_22_verify_webhook_receives_the_resolved_secret() -> None:
    """The vault is asked for the reference; the adapter gets the value behind it."""
    reference = "secret://00000000-0000-7000-8000-0000000000aa"
    chat, vault = _deliver(reference, "made-up-signing-value")
    assert vault.asked == [reference]
    assert chat.calls[0] == ("verify_webhook", "made-up-signing-value")

    # A value that is not a vault reference never reaches the adapter.
    chat, vault = _deliver("made-up-signing-value", "unused")
    assert (chat.calls, vault.asked) == ([], [])
    # Nor does a reference that resolves to a blank.
    chat, _ = _deliver(reference, "  ")
    assert chat.calls == []

    parameters = [n for n in inspect.signature(ChannelPort.verify_webhook).parameters if n != "self"]
    signature = f"`{ChannelPort.verify_webhook.__name__}({', '.join(parameters)})`"
    scheme = reference.split("//")[0] + "//"
    for paragraph in _paragraphs(5, signature):
        assert "`webhook_secret`" in paragraph
    for paragraph in _paragraphs(5, "`handshake`", f"`{scheme}`"):
        assert f"`{ChannelPort.verify_webhook.__name__}`" in paragraph


def test_slack_18_a_value_equal_to_a_stated_maximum_is_allowed(starter) -> None:
    """The maximum itself passes. One past it is refused."""
    module, _ = starter
    declared = importlib.import_module(module.package + ".settings")
    assert "maximum" in {field.name for field in dataclasses.fields(declared.Setting)}
    key = "desk.message.max_chars"
    setting = declared.Setting(key, None, maximum=4000)  # type: ignore[arg-type]
    registries = Registries((Registered(RegistryKind.SETTINGS, key, module.id, setting),))
    assert setting_refusal(registries, key, setting.maximum) is None
    assert setting_refusal(registries, key, setting.maximum - 1) is None
    refused = setting_refusal(registries, key, setting.maximum + 1)
    assert refused is not None and refused.code == "beyond_floor"

    source = Path(declared.__file__).name
    english, arabic = _paragraphs(3, f"`{source}`", "`allowed`", "`NetworkFloor`")
    assert f"equal to the maximum in `{source}` is allowed" in " ".join(english.split())
    assert f"تساوي الحد في `{source}` مسموحة" in " ".join(arabic.split())


def test_slack_23_inputs_is_a_top_level_key_and_the_channel_starter_has_none(
    starter, tmp_path: Path,
) -> None:
    """A top-level ``inputs`` is read and enforced. Under ``[settings]`` it is refused."""
    module, installed = starter
    registries = registries_at_start(installed)
    profiles = load_registered(installed)
    shipped = profiles["desk.profile"]
    assert shipped.inputs == ()
    written: list[str] = []
    apply_profile(shipped, profiles, installed, registries, TENANT, written.append)
    assert len(written) == 1

    base = (module.path / "profiles" / "desk.profile.toml").read_text(encoding="utf-8")
    key = "tenancy.contact.email"
    head, notices = base.split("[[notices]]", 1)

    def load(name: str, text: str):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return load_profile(path)

    top = load("top.toml", f'{head}inputs = ["{key}"]\n\n[[notices]]{notices}')
    assert top.inputs == (key,)
    with pytest.raises(ProfileRefused) as missing:
        apply_profile(top, profiles, installed, registries, TENANT, written.append)
    assert missing.value.problem.code == "missing_input"

    nested = load("nested.toml", f'{base}\n[settings]\ninputs = ["{key}"]\n')
    assert nested.inputs == ()
    with pytest.raises(ProfileRefused) as unknown:
        apply_profile(nested, profiles, installed, registries, TENANT, written.append)
    assert unknown.value.problem.code == "unknown_id"
    assert "'inputs'" in unknown.value.problem.message.en
    assert len(written) == 1  # neither refusal wrote anything

    field = next(f.name for f in dataclasses.fields(type(top)) if f.name == "inputs")
    for paragraph in _paragraphs(3, f"`{field}`", "`[settings]`"):
        assert "`value_type`" in paragraph
