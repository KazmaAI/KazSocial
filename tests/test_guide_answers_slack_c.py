"""The guide's answers to Slack STUCK items 26, 27, 28, 31, 33, 34 and 37 are true.

Each test runs the code first (the channel starter, the module check, the
approval desk) and shows the wrong choice being refused where the guide says it
is. Then it ties the answer to the section of both guides that gives it.
"""

from __future__ import annotations

import asyncio
import inspect
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.versions import KERNEL_VERSION, satisfies
from kazsocial.modules.channels.ports import (
    ChannelConnection, ChannelPort, ChatType, IncomingMessage, MessageKind, SentMessage,
)
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.effects.permit import needs_permit
from kazsocial.testing.channel import problems as channel_problems
from kazsocial.testing.profiles import profile_problems
from kazsocial.testing.support import port_method_problems
from test_module_template import _copy, _load

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "channel"

# Heading that opens and heading that closes each answering section.
_SECTIONS = {
    "staff": (("## 5. A staff channel", "## 6."), ("## 5. قناة الموظفين", "## 6.")),
    "starting": (("## 3. Start from the template", "### Ids"),
                 ("## 3. ابدأ من القالب", "### المعرّفات")),
    "answers": (("### The answers a builder needs", "## 4."),
                ("### أجوبة يحتاجها الباني", "## 4.")),
    "checklist": (("## 7. Checklist", None), ("## 7. قائمة التحقق", None)),
}


def _sections(name: str) -> dict[str, str]:
    """The named section of each guide, with line breaks folded to one space."""
    out = {}
    for language, suffix, (start, end) in zip(("en", "ar"), ("", ".ar"), _SECTIONS[name]):
        text = (ROOT / "docs" / f"10-developer-guide{suffix}.md").read_text(encoding="utf-8")
        first = text.index("\n" + start)
        last = len(text) if end is None else text.index("\n" + end, first + 1)
        out[language] = " ".join(text[first:last].split())
    return out


def _guides_say(section: str, *values: str, en: tuple[str, ...] = (), ar: tuple[str, ...] = ()) -> None:
    for language, text in _sections(section).items():
        for value in (*values, *(en if language == "en" else ar)):
            assert value in text, (language, section, value)


class _Channel:
    """A fresh copy of the channel starter, checked the way the builder checks it."""

    def __init__(self, base: Path, name: str) -> None:
        self.dest = base / name
        _copy(self.dest, "channel", name)
        self.id = f"{name}ch.channel"
        self.package = f"kazsocial_{name}_channel"
        self.root = self.dest / self.package

    def change(self, relative: str, old: str, new: str) -> None:
        path = self.root / relative
        text = path.read_text(encoding="utf-8")
        assert old in text, (relative, old)
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")

    def load(self):
        return _load(self.dest, self.id, self.package)

    def problems(self) -> list[str]:
        return channel_problems(*self.load())


@pytest.fixture(autouse=True)
def _restore_path(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))


# A module check takes seconds, so it runs twice: once on the starter as copied,
# and once on one copy that makes every wrong choice below at the same time.

_REFUSED_KERNEL = f">={KERNEL_VERSION.split('.')[0]}.{int(KERNEL_VERSION.split('.')[1]) + 1},<1"


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    before = list(sys.path)
    channel = _Channel(tmp_path_factory.mktemp("clean"), "fig")
    found = channel.problems()
    sys.path[:] = before
    return channel, found


@pytest.fixture(scope="module")
def broken(tmp_path_factory):
    before = list(sys.path)
    channel = _Channel(tmp_path_factory.mktemp("broken"), "gum")
    # 26: a pure method that raises, and an outward one that answers.
    channel.change(
        "adapters/channel.py",
        "async def parse_webhook(self, headers, body):\n        del headers, body\n        return ()",
        "async def parse_webhook(self, headers, body):\n        del headers, body\n        self._not_wired()",
    )
    channel.change(
        "adapters/channel.py",
        "del ctx, connection, commands\n        self._not_wired()",
        "del ctx, connection, commands",
    )
    # 34: a kernel range this kernel is not in.
    channel.change("module.toml", f'kernel = "{_span()}"', f'kernel = "{_REFUSED_KERNEL}"')
    # 37: no forced row security, and two network-only things.
    sql = next((channel.root / "migrations").glob("*.sql"))
    body = sql.read_text(encoding="utf-8")
    forced = next(line for line in body.split("\n") if "force row level security" in line)
    sql.write_text(
        body.replace(forced + "\n", "")
        + "\ninsert into conv_private_kinds (kind) values ('gumch.dm');\n",
        encoding="utf-8",
    )
    (channel.root / "deletions.py").write_text(
        '''"""Made up."""\n\n\ndef on_network_deletion() -> None:\n    """Made up."""\n''',
        encoding="utf-8",
    )
    found = channel.problems()
    sys.path[:] = before
    return channel, found


def _span() -> str:
    """The kernel range the starter declares."""
    path = TEMPLATE / "kazsocial_desk_channel" / "module.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))["kernel"]


def _starter_adapter():
    sys.path.insert(0, str(TEMPLATE))
    from kazsocial_desk_channel.adapters.channel import DeskChannel

    return DeskChannel


def _pure_methods() -> set[str]:
    return {
        name for name in ChannelPort.__abstractmethods__
        if getattr(getattr(ChannelPort, name), "__kazsocial_pure__", False)
    }


# -- 26: which channel methods may answer without being wired ------------------

def test_only_the_pure_methods_of_a_staff_channel_answer() -> None:
    adapter = _starter_adapter()()
    pure = _pure_methods()
    closed = {"verify_webhook": False, "handshake": None, "parse_webhook": ()}
    assert pure == set(closed)
    for name in sorted(ChannelPort.__abstractmethods__):
        method = getattr(adapter, name)
        args = [None] * len(inspect.signature(method).parameters)
        if name == "verify_webhook":
            args = [{}, b"", ""]
        if name in pure:
            assert asyncio.run(method(*args)) == closed[name], name
        else:
            with pytest.raises(NotWired):
                asyncio.run(method(*args))
    # A staff command reaches KazSocial in the parsed message.
    assert {"command", "args", "button_payload"} <= set(IncomingMessage.__dataclass_fields__)
    _guides_say("staff", "NotWired", "`command`", "`args`", "`button_payload`",
                *(f"`{name}`" for name in sorted(pure)), "`acknowledge`")


def test_the_check_refuses_the_wrong_choice_for_parse_and_register(clean, broken) -> None:
    assert clean[1] == []
    found = broken[1]
    assert any("parse_webhook: a pure method raised NotWired" in item for item in found), found
    assert any(
        "register_commands" in item and "instead of raising NotWired" in item for item in found
    ), found


# -- 27: a staff send takes no permit, and the card is journalled ---------------

def test_a_card_goes_out_inside_the_journal_and_without_a_permit(monkeypatch) -> None:
    for name in ChannelPort.__abstractmethods__:
        assert "permit" not in inspect.signature(getattr(ChannelPort, name)).parameters, name
    inside: list[bool] = []
    sends: list[bool] = []
    intents: list[tuple[object, dict]] = []

    class Adapter:
        async def send_card(self, ctx, connection, chat_id, card):
            sends.append(bool(inside))
            return SentMessage(external_id="made-up-1", chat_id=chat_id)

    class Switches:
        async def engaged_for(self, ctx, **kwargs):
            return None

    class Effects:
        _kill_switches = Switches()
        run_action = True

        async def perform(self, ctx, intent, action, **kwargs):
            intents.append((intent, kwargs))
            record = SimpleNamespace(id=uuid4())
            if not self.run_action:
                return EffectResult(Outcome.DONE, record.id)
            inside.append(True)
            try:
                return await action(record)
            finally:
                inside.pop()

    link = SimpleNamespace(id=uuid4(), member_id=uuid4(), direct_chat_id="chat-1")

    class Links:
        async def card_recipients(self, ctx, connection_id):
            return (link,)

    async def nothing(*args, **kwargs):
        return None

    async def yes(*args, **kwargs):
        return True

    async def stored(ctx, request_id, found, draft_id, number, card_id):
        return card_id, None

    effects = Effects()
    desk = ApprovalDesk(None, Adapter(), None, nothing, links=Links(), effects=effects)
    desk.connection = ChannelConnection(id=uuid4(), kind="slack", name="made up", adapter="x.y")
    for name, fake in (("_require_open", nothing), ("_may_review", yes),
                       ("_insert_card", stored), ("_note", nothing)):
        monkeypatch.setattr(desk, name, fake)
    ctx = _ctx()
    interaction = SimpleNamespace(account_id=uuid4())
    draft = SimpleNamespace(id=uuid4())
    version = SimpleNamespace(number=1, text="made up reply", needs_person=False)
    asyncio.run(desk.send_card(ctx, interaction, uuid4(), draft, version))
    assert sends == [True]
    intent, kwargs = intents[0]
    assert kwargs.get("permit") is None
    assert needs_permit(intent.kind) is False
    # The journal decides: when it does not run the action, nothing is sent.
    effects.run_action = False
    asyncio.run(desk.send_card(ctx, interaction, uuid4(), draft, version))
    assert sends == [True] and len(intents) == 2
    _guides_say("staff", "`Permit`", en=("KazSocial journals the call",),
                ar=("KazSocial يسجّل النداء في الدفتر",))


def test_a_staff_send_that_asks_for_a_permit_is_refused() -> None:
    DeskChannel = _starter_adapter()

    class AsksPermit(DeskChannel):
        async def send_card(self, ctx, permit, connection, chat_id, card):
            return None

    found = port_method_problems(AsksPermit, ChannelPort)
    assert any("send_card wrong port signature" in item for item in found), found


# -- 28: text that arrives from the chat app is not stored ---------------------

def _ctx() -> Context:
    return Context(TenantId(uuid4()), Actor(ActorKind.SYSTEM, "test"), trace_id=str(uuid4()))


def test_the_desk_stores_no_inbound_text(monkeypatch) -> None:
    written: list[str] = []
    said = "made up words a member typed"
    inbox: list[str] = []

    class Session:
        def __getattr__(self, name):
            async def run(sql, params=()):
                written.append(f"{sql} {params}")
            return run

        async def fetch_value(self, sql, params=()):
            if "kazsocial_tenant_active" in sql:
                return True  # a read: nothing is stored by it
            written.append(f"{sql} {params}")

    class Database:
        async def transaction(self, ctx, work):
            return await work(Session())

        read = transaction

    class Links:
        async def take_attempt(self, ctx, kind, sender):
            written.append(f"attempt {sender}")
            return True

        async def redeem_code(self, ctx, *args):
            written.append(f"redeem {args}")
            return None

    class Value:
        def reveal(self):
            return "made-up-secret"

    class Vault:
        async def resolve(self, ctx, ref):
            return Value()

    class Adapter:
        config = {"secrets": Vault()}

        async def verify_webhook(self, headers, body, secret):
            return True

        async def parse_webhook(self, headers, body):
            return (IncomingMessage(
                MessageKind.TEXT, "chat-1", ChatType.DIRECT, "sender-1", "m-1",
                datetime.now(timezone.utc), text=inbox[-1],
            ),)

    async def nothing(*args, **kwargs):
        return None

    async def yes(*args, **kwargs):
        return True

    desk = ApprovalDesk(Database(), Adapter(), None, nothing, links=Links())
    desk.connection = ChannelConnection(
        id=uuid4(), kind="slack", name="made up", adapter="x.y",
        secret_refs={"webhook_secret": f"secret://{uuid4()}"},
    )
    monkeypatch.setattr(desk, "_open", yes)
    inbox.append(said)
    asyncio.run(desk.receive(_ctx(), {}, b"{}"))
    assert written == []
    # The same path is live: a link code is acted on.
    inbox.append("link 0123abcd")
    asyncio.run(desk.receive(_ctx(), {}, b"{}"))
    assert any(item.startswith("redeem") for item in written), written
    _guides_say("staff", en=("Do not store inbound text as something a member said",),
                ar=("لا تخزّن النص الوارد على أنه شيء قاله عضو",))


# -- 31: what goes under options_on --------------------------------------------

def test_a_channel_profile_lists_the_channel_and_no_table(tmp_path: Path) -> None:
    channel = _Channel(tmp_path, "cedar")
    module, installed = channel.load()
    profile = next((channel.root / "profiles").glob("*.toml"))
    listed = f'options_on = ["{channel.id}"]'
    assert listed in profile.read_text(encoding="utf-8")
    assert profile_problems(module, installed) == []
    migration = next((channel.root / "migrations").glob("*.sql")).read_text(encoding="utf-8")
    table = migration.split("create table ")[1].split()[0]
    options = (channel.root / "options.py").read_text(encoding="utf-8")
    option = options.split(f'"table:{table}"')[0].split('Option("')[-1].split('"')[0]
    profile.write_text(
        profile.read_text(encoding="utf-8").replace(
            listed, f'options_on = ["{channel.id}", "{option}"]', 1),
        encoding="utf-8",
    )
    found = profile_problems(module, installed)
    assert any(f"A table is not a choice: '{option}'" in item for item in found), found
    _guides_say("answers", "`options_on`")
    _guides_say("answers", en=("A table option and a pure helper stay out",),
                ar=("وخيار الجدول والمساعد الخالص يبقيان خارجا",))


# -- 33: which words need both languages ---------------------------------------

def test_titles_and_notices_need_arabic_and_notes_do_not(clean, tmp_path: Path) -> None:
    assert clean[1] == []  # the module check accepts the English-only notes
    channel = _Channel(tmp_path, "dune")
    module, installed = channel.load()
    options = (channel.root / "options.py").read_text(encoding="utf-8")
    assert 'notes="ChannelPort stub.' in options  # an English-only note
    assert profile_problems(module, installed) == []
    with pytest.raises(ValueError, match="no Arabic letter"):
        Bilingual("Staff chats", "Staff chats")
    profile = next((channel.root / "profiles").glob("*.toml"))
    lines = profile.read_text(encoding="utf-8").split("\n")
    kept = [line for line in lines if not line.startswith("ar = ")]
    assert len(kept) == len(lines) - 1
    profile.write_text("\n".join(kept), encoding="utf-8")
    found = profile_problems(module, installed)
    assert any("A notice needs English and Arabic" in item for item in found), found
    _guides_say("staff", en=("Notes and comments may be English. Titles and notices are English and Arabic",),
                ar=("الملاحظات والتعليقات يجوز أن تكون بالإنجليزية. "
                     "العناوين والتنبيهات بالإنجليزية والعربية",))


# -- 34: the kernel range is checked, against the kernel version ---------------

def test_the_kernel_range_is_checked_against_the_kernel_not_the_package(clean, broken) -> None:
    package = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    span = _span()
    assert satisfies(KERNEL_VERSION, span) and not satisfies(package, span)
    assert clean[1] == []
    assert any(f"needs kernel {_REFUSED_KERNEL}" in item for item in broken[1]), broken[1]
    _guides_say("starting", f"`{package}`", f"`{KERNEL_VERSION}`", "`kernel`")
    _guides_say("staff", f"`{span}`", f"`{package}`")


# -- 37: the network sample's rules that a channel does not have ----------------

def test_a_channel_needs_row_security_and_none_of_the_network_rows(clean, broken) -> None:
    channel, found = clean
    text = next((channel.root / "migrations").glob("*.sql")).read_text(encoding="utf-8")
    assert "tenant_id" in text and "force row level security" in text
    assert "conv_private_kinds" not in text and "lifted_at" not in text
    assert found == []
    for expected in (
        "row level security not forced", "registers a private interaction kind", "handles a network deletion",
    ):
        assert any(expected in item for item in broken[1]), (expected, broken[1])
    _guides_say("checklist", "`tenant_id`")
    _guides_say("staff", "`conv_private_kinds`", "`on_network_deletion`", "`NETWORKS`")
    _guides_say("checklist", en=("none of those network rows",), ar=("ولا شيء من صفوف الشبكة تلك",))


# -- 27 (no send_message), 28, 29, 32 and 36 ----------------------------------


def test_nothing_in_the_product_sends_a_message_or_records_an_incoming_one() -> None:
    """Slack 27 and 28: the facts the guide and the port docstring now state."""
    source = ROOT / "src" / "kazsocial"
    texts = {path: path.read_text(encoding="utf-8") for path in source.rglob("*.py")}

    def callers(call: str) -> list[str]:
        return sorted(
            path.name for path, text in texts.items()
            if call in text.replace("async def ", "def ")
            and "modules/channels" in path.as_posix() and "services" in path.parts
        )

    # The desk and the outbox call send_message inside the journal, so the
    # stop switch holds both. Nothing records an incoming message here.
    assert callers(".send_message(") == ["desk.py", "service.py"]
    assert callers(".record_message(") == []
    from kazsocial.modules.channels import ports

    assert "every message in and out is kept" not in ports.__doc__
    _guides_say("staff", "`ChannelPort.send_message`")


def test_a_channel_starter_declares_no_number_and_an_undeclared_one_is_refused(
    clean, tmp_path: Path,
) -> None:
    """Slack 29: a number is declared only when stated; the profile cannot invent one."""
    assert clean[1] == []
    channel = _Channel(tmp_path, "elm")
    module, installed = channel.load()
    import importlib

    assert importlib.import_module(channel.package + ".settings").SETTINGS == ()
    profile = next((channel.root / "profiles").glob("*.toml"))
    profile.write_text(
        profile.read_text(encoding="utf-8").replace(
            "[[notices]]", f'[settings]\n"{channel.id[:-8]}.message.max" = 200\n\n[[notices]]', 1),
        encoding="utf-8",
    )
    found = profile_problems(module, installed)
    assert any("Unknown id" in item for item in found), found
    _guides_say("checklist", en=("only when the platform states the number",),
                ar=("عندما تذكر المنصة الرقم",))


def test_a_notice_is_what_the_guides_say(tmp_path: Path) -> None:
    """Slack 32: several notices, one of them real terms for a network."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.modules.profiles.ports import Notice
    from kazsocial.testing.profiles import _terms_sentences

    from kazsocial.kernel.registry import Registered, Registries, RegistryKind

    registries = Registries((
        Registered(RegistryKind.NETWORKS, "place.network", "place.network", None),
    ))
    dated = B("Read on 16 December 2026.", "قُرئت في 16 ديسمبر 2026.")
    good = Notice(dated, "https://place.example/terms")
    no_source = Notice(dated, "")
    no_date = Notice(B("Read the terms.", "اقرأ الشروط."), "https://place.example/terms")
    not_a_page = Notice(dated, "docs/terms.md")

    def refused(*notices) -> bool:
        return bool(_terms_sentences("made.up", notices, {"place.network"}, registries))

    assert refused() and refused(no_source) and refused(no_date) and refused(not_a_page)
    assert not refused(good) and not refused(no_source, good)
    assert not _terms_sentences("made.up", (), set(), registries)  # no network, no rule
    with pytest.raises(ValueError):
        B("Read", "Read")  # both languages are required of every notice

    for language in ("en", "ar"):
        text = (ROOT / "docs" / ("10-developer-guide.md" if language == "en"
                else "10-developer-guide.ar.md")).read_text(encoding="utf-8")
        flat = " ".join(text.split())
        for token in ("`[[notices]]`", "`en`", "`ar`", "`source`"):
            assert token in flat, (language, token)


def test_every_port_method_is_printed_with_its_parameters() -> None:
    """Slack 36: the block is written from the ports; dropping a method is drift."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "gen_contracts", ROOT / "scripts" / "gen_guide_contracts.py")
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    from kazsocial.modules.channels.ports import ChannelLinkStore
    from kazsocial.modules.conversations.ports import NetworkPort

    for port in (ChannelPort, ChannelLinkStore, NetworkPort):
        names = generator.port_methods(port)
        # A contract default, such as NetworkPort.text_length, is printed too.
        # It is not abstract: dropping it from the block is still drift.
        expected = set(port.__abstractmethods__) | {
            name for name, value in vars(port).items()
            if getattr(value, "__kazsocial_contract__", False)
        }
        assert set(names) == expected, port.__name__
        for language, path in generator.GUIDES.items():
            text = generator._read(path)
            block = text.split("<!-- contract:methods -->")[1].split("<!-- /contract:methods -->")[0]
            for name in names:
                wanted = [p for p in inspect.signature(getattr(port, name)).parameters if p != "self"]
                line = next(l for l in block.splitlines() if l.startswith(f"{name}(")
                            and all(f"{p}:" in l for p in wanted))
                assert line, (language, name)
            assert f"`{port.__name__}`" in block
    # A changed block is caught by the drift test's own comparison.
    path = generator.GUIDES["en"]
    broken = generator._read(path).replace("leave_chat(", "gone_chat(", 1)
    assert generator.guide_with_blocks(broken, "en") != broken
