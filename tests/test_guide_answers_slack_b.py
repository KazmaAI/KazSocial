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

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.loader import find_builtin, find_plugins
from kazsocial.kernel.registry import Registered, Registries, RegistryKind, registries_at_start
from kazsocial.modules.channels.ports import ChannelConnection, ChannelPort
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.profiles.services.profiles import (
    ProfileRefused,
    apply_profile,
    load_profile,
    load_registered,
    setting_refusal,
)
from kazsocial.modules.security.ports import SecretValue
from kazsocial.testing.channel import problems as channel_problems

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
    value = "kazsocial_desk_channel"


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


def _deliver(reference: str, plain: str, refused: str = "") -> tuple[_Chat, _Vault]:
    """One webhook through ApprovalDesk.receive, which refuses by name when *refused* is given."""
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
    if refused:
        with pytest.raises(ConfigError, match=refused):
            asyncio.run(desk.receive(ctx, {}, b"{}"))
    else:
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
    chat, vault = _deliver("made-up-signing-value", "unused", "not a secret:// reference")
    assert (chat.calls, vault.asked) == ([], [])
    # Nor does a reference that resolves to a blank.
    chat, _ = _deliver(reference, "  ", "secret is empty")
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


# -- items 14, 16, 17, 19, 24, 25 and Discord 10 -------------------------------


def _says(*tokens: str, en: tuple[str, ...] = (), ar: tuple[str, ...] = ()) -> None:
    """Every token is in section 5 of both guides, line breaks folded."""
    for language, text, extra in zip(("en", "ar"), GUIDES, (en, ar)):
        section = " ".join(text.split("\n## 5. ", 1)[1].split("\n## 6. ", 1)[0].split())
        for token in (*tokens, *extra):
            assert token in section, (language, token)


def test_slack_14_the_webhook_route_verifies_before_it_answers() -> None:
    """The route works. A body is verified before a ping is answered; a query has no body."""
    from types import SimpleNamespace

    from kazsocial.modules.channels.ports import WebhookReply
    from kazsocial.modules.channels.services.service import ChannelService

    calls: list[str] = []

    class Desk:
        signed = True

        async def verified(self, ctx, headers, body):
            calls.append("verified")
            return self.signed

        async def handshake(self, headers, query, body):
            calls.append("handshake")
            return WebhookReply(200, b"pong") if body == b"ping" or query else None

        async def receive(self, ctx, headers, body):
            calls.append("receive")
            return self.signed

    async def route(key):
        return (TenantId(uuid4()), object()) if key == "key" else None

    async def for_connection(ctx, connection):
        return desk

    desk = Desk()
    service = ChannelService(
        SimpleNamespace(route=route), None, None, {},  # type: ignore[arg-type]
        desks=SimpleNamespace(for_connection=for_connection),
    )

    def ask(key, query, body):
        calls.clear()
        return asyncio.run(service.receive_webhook(key, {}, query, body)), list(calls)

    assert ask("key", {}, b"ping") == (WebhookReply(200, b"pong"), ["verified", "handshake"])
    assert ask("key", {"challenge": "1"}, b"")[1] == ["handshake"]
    assert ask("key", {}, b"press")[1] == ["verified", "handshake", "receive"]
    desk.signed = False
    refused = ask("key", {}, b"ping")
    assert refused[0].status == 401 and refused[1] == ["verified"]
    assert ask("other", {}, b"ping") == (refused[0], [])
    _says(
        "`ChannelService.receive_webhook`", "`hooks/channels/{webhook_key}`",
        '`settings["webhook_key"]`', "`runtime.channels`",
        en=("A request with a body is verified first", "The web application serves it at"),
        ar=("الطلب الذي له متن يُتحقق منه أولا", "ويخدمه تطبيق الويب على"),
    )


def test_slack_16_a_stub_names_no_host_and_the_runtime_passes_no_endpoint(
    starter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial import composition
    from kazsocial.kernel.errors import NotWired

    module, _ = starter
    adapter_cls = importlib.import_module(module.package + ".adapters.channel").DeskChannel

    class Http:
        calls: list[object] = []

        async def request(self, ctx, request):
            self.calls.append(request)

    with pytest.raises(NotWired):
        asyncio.run(adapter_cls({"http": Http(), "endpoint": "https://127.0.0.1/"}).send_card(
            None, None, "chat", None))
    assert Http.calls == []

    seen: dict[str, object] = {}

    class Stop(Exception):
        pass

    def capture(modules, registries, config):
        seen.update(config)
        raise Stop

    monkeypatch.setattr(composition, "build_registry", capture)
    with pytest.raises(Stop):
        composition.build_runtime(composition.RuntimeNeeds(
            database=object(), registries=object(), modules=(), secrets=object(),
            models=object(), http=object(),
        ))
    assert sorted(seen) == ["allow_private", "database", "http", "secrets"]
    _says(*(f"`{key}`" for key in seen), "`registry`", "`endpoint`")


def test_slack_17_the_default_timeout_is_the_one_the_guides_name() -> None:
    from kazsocial.modules.security.ports import OutboundRequest

    default = OutboundRequest(method="POST", url="https://127.0.0.1/").timeout_s
    _says(f"`OutboundRequest.timeout_s` ", en=(f"defaults to {default}",), ar=(f"أصله {default}",))


def test_slack_19_the_stated_code_lifetime_is_the_stores() -> None:
    """Which figure a module declares for itself stays advice; this one is a fact."""
    from kazsocial.modules.channels.adapters import store_postgres

    minutes = int(store_postgres.CODE_TTL.total_seconds() // 60)
    _says("`CODE_TTL`", en=(f"expires after {minutes} minutes",),
          ar=(f"بعد {minutes} دقيقة",))


def test_slack_24_the_starter_simulator_replaces_the_earlier_code(starter) -> None:
    """The production store is tested against a database in the database file."""
    module, _ = starter
    sim = importlib.import_module(module.package + ".simulator").DeskChannelSimulator()
    first = sim.issue_code("member-1")
    other = sim.issue_code("member-2")
    second = sim.issue_code("member-1")
    assert second != first
    with pytest.raises(ValueError, match="unknown code"):
        sim.redeem(first)
    assert sim.redeem(second) == "member-1"
    assert sim.redeem(other) == "member-2"
    _says(en=("a new code for a member replaces the earlier one",
              "replaces that member's earlier one"),
          ar=("والرمز الجديد لعضو يستبدل رمزه السابق",
              "والرمز الجديد يستبدل رمز ذلك العضو السابق"))


def test_slack_25_the_card_carries_buttons_and_the_desk_stores_the_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.modules.channels.ports import OutgoingCard, SentMessage

    names = {item.name for item in dataclasses.fields(OutgoingCard)}
    assert "buttons" in names and not names & {"draft_id", "version", "draft_version"}

    inserted: list[tuple] = []
    cards: list[OutgoingCard] = []

    class Adapter:
        async def send_card(self, ctx, connection, chat_id, card):
            cards.append(card)
            return SentMessage(external_id="made-up", chat_id=chat_id)

    class Effects:
        class _kill_switches:
            @staticmethod
            async def engaged_for(ctx, **kwargs):
                return None

        async def perform(self, ctx, intent, action, **kwargs):
            await action(SimpleNamespace(id=uuid4()))
            return EffectResult(Outcome.DONE, uuid4())

    link = SimpleNamespace(id=uuid4(), member_id=uuid4(), direct_chat_id="chat")

    class Links:
        async def card_recipients(self, ctx, connection_id):
            return (link,)

    async def nothing(*args, **kwargs):
        return None

    async def yes(*args, **kwargs):
        return True

    async def insert(ctx, request_id, found, draft_id, number, card_id):
        inserted.append((draft_id, number))
        return card_id, None  # the stored card's id, which the buttons name, and its end

    desk = ApprovalDesk(None, Adapter(), None, nothing, links=Links(), effects=Effects())
    desk.connection = ChannelConnection(id=uuid4(), kind="k", name="n", adapter="x.y")
    for name, fake in (("_require_open", nothing), ("_may_review", yes),
                       ("_insert_card", insert), ("_note", nothing)):
        monkeypatch.setattr(desk, name, fake)
    draft = SimpleNamespace(id=uuid4())
    ctx = Context(TenantId(uuid4()), Actor(ActorKind.SYSTEM, "test"), trace_id="card")
    asyncio.run(desk.send_card(
        ctx, SimpleNamespace(account_id=uuid4()), uuid4(), draft,
        SimpleNamespace(number=3, text="made up", needs_person=False),
    ))
    assert inserted == [(draft.id, 3)]
    assert str(draft.id) not in repr(cards[0])  # nor does the card name the draft
    _says("`OutgoingCard`", "`buttons`", "`draft_id`", "`version`",
          en=("no draft id or version",), ar=("ولا تحمل معرّف مسودة ولا نسخة",))


def test_discord_10_the_security_verifier_covers_both_algorithms_and_never_raises() -> None:
    from kazsocial.modules.security import ports as security
    from kazsocial.modules.security.adapters.signing import Ed25519Signer, HmacSha256Signer

    assert {item.name for item in security.SignatureAlgorithm} == {"HMAC_SHA256", "ED25519"}
    for algorithm in security.SignatureAlgorithm:
        scheme = security.SignatureScheme(
            algorithm=algorithm, signature_header="x-signature", timestamp_header=None,
            message_id_header=None, signed="{body}",
            signature_encoding=security.SignatureEncoding.HEX, signature_prefix="",
            secret_encoding=security.SignatureEncoding.HEX, secret_prefix="",
        )
        for headers in ({}, {"x-signature": "not hex"}, {"x-signature": "ab" * 64}):
            assert security.verify_signed_request(
                scheme, "ab" * 32, headers, b"x", now=0, tolerance_s=0,
            ) is False
    for signer in (Ed25519Signer, HmacSha256Signer):
        assert "ctx" in inspect.signature(signer.verify).parameters
    _says(
        f"`{security.SignatureScheme.__name__}`", "`verify_webhook`",
        f"`{security.verify_signed_request.__name__}(scheme, secret, headers, body,",
        "`kazsocial.modules.security.ports`", f"`{security.RequestSignerPort.__name__}`",
        f"`{Ed25519Signer.option_id}`", f"`{HmacSha256Signer.option_id}`",
        "`Context`", f"`{security.SecretRef.__name__}`",
    )


# -- the refused card: what the journal records --------------------------------


@pytest.mark.parametrize(("error", "recorded"), [("NotWired", "unknown"),
                                                 ("RefusedBeforeEffect", "refused")])
def test_a_send_that_raises_is_recorded_as_the_guides_say(error: str, recorded: str) -> None:
    from types import SimpleNamespace

    from kazsocial.kernel import errors
    from kazsocial.kernel.effects import Outcome
    from kazsocial.modules.effects.ports import EffectIntent
    from kazsocial.modules.effects.services.service import EffectService

    record = SimpleNamespace(id=uuid4())
    seen: list[str] = []

    class Journal:
        async def in_transaction(self):
            return False

        async def begin(self, ctx, intent, slot):
            return SimpleNamespace(claimed=True, record=record)

        async def refuse(self, ctx, effect_id, *, detail):
            seen.append(Outcome.REFUSED.value)

        async def finish(self, ctx, effect_id, result):
            seen.append(result.outcome.value)
            return SimpleNamespace(
                status=result.outcome, id=effect_id, external_id=None, detail=result.detail)

    class Switches:
        async def engaged_for(self, ctx, **kwargs):
            return None

    async def act(found):
        raise (errors.NotWired("x.y") if error == "NotWired"
               else errors.RefusedBeforeEffect("Not sent. لم يرسل.", reason="made up"))

    intent = EffectIntent(kind="channel.card", target=str(uuid4()), idempotency_key="k",
                          request_digest="d", summary="A card.")
    service = EffectService(Journal(), Switches(), None)
    ctx = Context(TenantId(uuid4()), Actor(ActorKind.SYSTEM, "test"), trace_id="card")
    result = asyncio.run(service.perform(ctx, intent, act, autonomous=True))
    assert result.outcome.value == recorded
    assert seen == [recorded]
    assert seen[0] != Outcome.DONE.value
    _says(f"`{errors.RefusedBeforeEffect.__name__}`", f"`{errors.NotWired.__name__}`",
          en=("as an unknown outcome",), ar=("كنتيجة مجهولة",))
