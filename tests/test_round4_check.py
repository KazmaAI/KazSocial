"""Round 4: the module check's blind spots and false refusals.

Made-up words only. The outside modules are built by the helpers of
``test_outside_conformance``.
"""

from __future__ import annotations

import re
from pathlib import Path
from uuid import uuid4

import pytest

import test_outside_conformance as outside
from test_owner_without_superuser import _OWNER, boss  # noqa: F401 - the fixture
from test_start import run

_ROOT = Path(__file__).resolve().parents[1]


def _replying(tmp_path: Path, package: str, reply: str, extra: str = "") -> list:
    """The problems of a network whose wired reply has the body *reply*."""
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, outside._PORT_FETCH, reply)
    adapter = tmp_path / package / "adapters" / "network.py"
    if extra:
        adapter.write_text(
            adapter.read_text(encoding="utf-8").replace(
                '    option_id = "sample.network"\n',
                '    option_id = "sample.network"\n' + extra,
            ),
            encoding="utf-8",
        )
    module, installed = outside._load(tmp_path, package, "sample.network")
    return problems(module, installed)


def _sends_first(send: str, refuse: str) -> str:
    """A reply that calls out before it looks at the permit."""
    return (
        "        from datetime import datetime, timezone\n"
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        f"        {send}\n"
        "        if not permit.allows(\n"
        '            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),\n'
        "            datetime.now(timezone.utc),\n"
        "        ):\n"
        f"            {refuse}\n"
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )


@pytest.mark.parametrize("refuse", [
    "return EffectResult(Outcome.REFUSED, uuid4())",
    "raise RuntimeError('the permit does not cover this call')",
], ids=["returns-refused", "raises"])
def test_a_send_before_the_permit_is_refused(tmp_path: Path, refuse: str) -> None:
    package = "kx_r4_first_" + ("raises" if "raise" in refuse else "returns")
    found = _replying(
        tmp_path, package, _sends_first('await self.config["http"].request(ctx, "made-up")', refuse),
    )
    codes = [item.code for item in found if hasattr(item, "code")]
    assert "sent_before_refusing_a_permit" in codes, found


def test_a_send_on_the_modules_own_simulator_is_seen(tmp_path: Path) -> None:
    own = (
        "\n    @classmethod\n"
        "    def for_check(cls):\n"
        "        class Wire:\n"
        "            async def request(self, ctx, request):\n"
        "                return None\n"
        '        return {"sample.wire": Wire()}\n\n'
    )
    found = _replying(
        tmp_path, "kx_r4_own_wire",
        _sends_first(
            'await self.config["sample.wire"].request(ctx, "made-up")',
            "return EffectResult(Outcome.REFUSED, uuid4())",
        ),
        extra=own,
    )
    codes = [item.code for item in found if hasattr(item, "code")]
    assert "sent_before_refusing_a_permit" in codes, found


def test_a_send_after_the_permit_is_not_reported(tmp_path: Path) -> None:
    reply = outside._PORT_REPLY.replace(
        "        return EffectResult(Outcome.DONE, uuid4())\n",
        '        await self.config["http"].request(ctx, "made-up")\n'
        "        return EffectResult(Outcome.DONE, uuid4())\n",
    )
    found = _replying(tmp_path, "kx_r4_good", reply)
    assert not [item for item in found if "permit" in str(item)], found


def _fetching(account: str, *, kind: str = "sample.private_note") -> str:
    """A wired fetch_new that returns one correctly typed interaction."""
    return (
        "        from datetime import datetime, timezone\n"
        "        from kazsocial.modules.conversations.ports import (\n"
        "            FetchResult, ReceivedInteraction, Visibility,\n"
        "        )\n"
        "        return FetchResult((ReceivedInteraction(\n"
        f'            network=NetworkId("sample.network"), external_account_id="{account}",\n'
        f'            kind="{kind}", external_id="made-up-1", external_user_id="made-up-user",\n'
        "            occurred_at=datetime.now(timezone.utc), visibility=Visibility.PRIVATE,\n"
        '            text="made up", conversation_external_id="made-up-thread",\n'
        '        ),), "made-up-cursor")\n'
    )


def _polling(tmp_path: Path, package: str, fetch: str) -> list:
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, fetch, outside._PORT_REPLY)
    module, installed = outside._load(tmp_path, package, "sample.network")
    return [str(item) for item in problems(module, installed)]


def test_a_correct_polled_interaction_completes_the_intake(tmp_path: Path, monkeypatch) -> None:
    from kazsocial.testing import binding

    stored: list = []
    real = binding._Conversations.advance_intake

    async def advance(self, ctx, cursor, interactions, **more):
        batch = await real(self, ctx, cursor, interactions, **more)
        stored.append(batch)
        return batch

    monkeypatch.setattr(binding._Conversations, "advance_intake", advance)
    found = _polling(tmp_path, "kx_r4_intake", _fetching("harbour-account"))
    assert not [item for item in found if "intake" in item or "fetch_new" in item], found
    assert stored and len(stored[0].interaction_ids) == 1


@pytest.mark.parametrize("fetch, raised", [
    (_fetching("another-account"), "PolicyRefused"),
    (_fetching("harbour-account", kind="sample.not_declared"), "UnregisteredInteraction"),
    ("        raise ValueError('made up')\n", "ValueError"),
], ids=["wrong-account", "wrong-kind", "raises"])
def test_an_intake_that_fails_is_reported(tmp_path: Path, fetch: str, raised: str) -> None:
    package = "kx_r4_intake_" + raised.lower()
    found = _polling(tmp_path, package, fetch)
    failed = [item for item in found if "intake did not complete" in item]
    assert len(failed) == 1, found
    if raised != "UnregisteredInteraction":
        assert raised in failed[0], failed


def test_the_doubles_take_what_the_port_takes() -> None:
    """The check's conversation double accepts every argument of the real intake."""
    import inspect

    from kazsocial.modules.conversations.ports import ConversationStorePort
    from kazsocial.testing.binding import _Conversations

    real = inspect.signature(ConversationStorePort.advance_intake).parameters
    double = inspect.signature(_Conversations.advance_intake).parameters
    assert set(real) == set(double)


_LIMIT_SETTINGS = (
    "from types import SimpleNamespace\n"
    "from kazsocial.kernel.i18n import Bilingual\n"
    "SETTINGS = (SimpleNamespace(\n"
    "    id='sample.reply.max_chars', title=Bilingual('Longest reply', 'أطول رد'),\n"
    "    default=500, minimum=1, maximum=500),)\n"
)


def _limited(over: str, *, read: str = 'self.config.get("settings")') -> str:
    """A wired reply that keeps this organisation's limit, refusing as *over* says."""
    return (
        "        from datetime import datetime, timezone\n"
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        from kazsocial.kernel.errors import RefusedBeforeEffect\n"
        "        if not permit.allows(\n"
        '            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),\n'
        "            datetime.now(timezone.utc),\n"
        "        ):\n"
        "            return EffectResult(Outcome.REFUSED, uuid4())\n"
        f"        settings = {read}\n"
        "        if settings is None:\n"
        "            not_wired(self.option_id)\n"
        '        limit = await settings.value(ctx, "sample.reply.max_chars")\n'
        '        self.config["http"].seen_limits = getattr(\n'
        '            self.config["http"], "seen_limits", []) + [limit]\n'
        "        if len(content.text) > limit:\n"
        f"            {over}\n"
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )


def _limit_network(tmp_path: Path, package: str, reply: str, extra: str = "") -> list:
    outside._network(tmp_path, package)
    (tmp_path / package / "settings.py").write_text(_LIMIT_SETTINGS, encoding="utf-8")
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, outside._PORT_FETCH, reply)
    adapter = tmp_path / package / "adapters" / "network.py"
    if extra:
        adapter.write_text(
            adapter.read_text(encoding="utf-8").replace(
                '    option_id = "sample.network"\n',
                '    option_id = "sample.network"\n' + extra,
            ),
            encoding="utf-8",
        )
    from kazsocial.testing.network import problems

    module, installed = outside._load(tmp_path, package, "sample.network")
    said = problems(module, installed)
    # A module the check cannot build is never driven: the test would prove nothing.
    assert not [item for item in said if "declarations have problems" in str(item)], said
    return [str(item) for item in said if ".reply" in str(item)
            or " reply " in str(item) or "then refused" in str(item)]


_REFUSES = {
    "raises": 'raise RefusedBeforeEffect("Too long. أطول.", reason="reply_too_long")',
    "returns": "return EffectResult(Outcome.REFUSED, uuid4())",
}


@pytest.mark.parametrize("over", list(_REFUSES))
def test_a_strict_limit_may_be_kept_either_way(tmp_path: Path, over: str) -> None:
    assert _limit_network(tmp_path, "kx_r4_limit_" + over, _limited(_REFUSES[over])) == []


@pytest.mark.parametrize("over", list(_REFUSES))
def test_a_strict_refusal_after_a_send_is_refused(tmp_path: Path, over: str) -> None:
    sends = 'await self.config["http"].request(ctx, "made-up")\n            ' + _REFUSES[over]
    found = _limit_network(tmp_path, "kx_r4_late_" + over, _limited(sends))
    assert any("then refused" in item for item in found), found


def test_two_installed_modules_do_not_share_check_doubles(tmp_path: Path) -> None:
    """Another module's ``for_check`` supplies ``settings`` and a key of the first one."""
    from kazsocial.testing.network import problems

    other = (
        "\n    @classmethod\n"
        "    def for_check(cls):\n"
        '        return {"settings": object(), "api": object(), "database": object()}\n\n'
    )
    outside._network(tmp_path, "kx_r4_loud")
    loud = tmp_path / "kx_r4_loud" / "adapters" / "network.py"
    loud.write_text(loud.read_text(encoding="utf-8").replace(
        '    option_id = "sample.network"\n', '    option_id = "sample.network"\n' + other,
    ), encoding="utf-8")
    for path in (tmp_path / "kx_r4_loud").rglob("*"):
        if path.is_file() and path.suffix in {".py", ".toml", ".sql"}:
            text = path.read_text(encoding="utf-8").replace("sample", "louder")
            path.write_text(text.replace("0000000000e1", "0000000000e2"), encoding="utf-8")
    theirs, _all = outside._load(tmp_path, "kx_r4_loud", "louder.network")

    reply = _limited(_REFUSES["raises"], read='self.config["settings"]').replace(
        "        settings = ",
        '        if "api" in self.config or type(self.config["database"]) is object:\n'
        "            raise RuntimeError('another module reached this one')\n"
        "        settings = ",
    )
    outside._network(tmp_path, "kx_r4_quiet")
    (tmp_path / "kx_r4_quiet" / "settings.py").write_text(_LIMIT_SETTINGS, encoding="utf-8")
    outside._wire(tmp_path, "kx_r4_quiet")
    outside._actions(tmp_path, "kx_r4_quiet")
    outside._bodies(tmp_path, "kx_r4_quiet", outside._PORT_FETCH, reply)
    module, installed = outside._load(tmp_path, "kx_r4_quiet", "sample.network")
    said = [str(item) for item in problems(module, (*installed, theirs))]
    assert not [item for item in said if "declarations have problems" in item], said
    found = [item for item in said if "wired method" in item]
    assert found == [], found


_OWN_READER = (
    "\n    @classmethod\n"
    "    def for_check(cls):\n"
    "        class Reader:\n"
    "            async def value(self, ctx, setting_id):\n"
    "                raise RuntimeError('the module read its own reader')\n"
    "        class Database:\n"
    "            async def transaction(self, ctx, work):\n"
    "                raise RuntimeError('the module check has no database')\n"
    '        return {"settings": Reader(), "database": Database()}\n\n'
)


def test_the_checks_reader_is_the_one_both_paths_give(tmp_path: Path) -> None:
    """A module's own reader, or its database, does not replace the reader."""
    reply = _limited(_REFUSES["raises"], read='self.config["settings"]')
    assert _limit_network(tmp_path, "kx_r4_reader", reply, extra=_OWN_READER) == []


def test_a_module_gets_its_own_doubles_and_no_others(tmp_path: Path) -> None:
    from kazsocial.testing.binding import _config_for

    outside._network(tmp_path, "kx_r4_mine")
    module, installed = outside._load(tmp_path, "kx_r4_mine", "sample.network")
    other = tmp_path / "kx_r4_theirs"
    outside._network(tmp_path, "kx_r4_theirs")
    adapter = other / "adapters" / "network.py"
    adapter.write_text(adapter.read_text(encoding="utf-8").replace(
        '    option_id = "sample.network"\n',
        '    option_id = "sample.network"\n\n    @classmethod\n    def for_check(cls):\n'
        '        return {"database": object()}\n\n',
    ), encoding="utf-8")
    theirs, _all = outside._load(tmp_path, "kx_r4_theirs", "sample.network")
    both = (*installed, theirs)
    assert type(_config_for(both, checked=module).get("database")) is not object
    assert type(_config_for(both, checked=theirs)["database"]) is object


def test_the_starter_reply_keeps_its_limit_when_wired(tmp_path: Path) -> None:
    """The network starter's own ``within_reply_limit``, wired, is not called unwired."""
    import sys

    from kazsocial.kernel.loader import find_builtin, find_plugins
    from kazsocial.testing.network import problems

    sys.path.insert(0, str(_ROOT / "scripts"))
    from new_module import fill

    fill("network", "kxreply", tmp_path / "copy", title_ar="ردود")
    package = tmp_path / "copy" / "kazsocial_kxreply_network"
    adapter = package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    start = text.index("    async def reply(self")
    end = text.index("    async def within_reply_limit")
    adapter.write_text(text[:start] + (
        "    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        from kazsocial.kernel.ids import new_id\n\n"
        "        account = '' if account_id is None else str(account_id)\n"
        "        if all(outward_action(permit, ctx, kind, 'kxreply.network', account) == 'refused'\n"
        "               for kind in ('conversations.reply', 'kxreply.reply')):\n"
        "            return EffectResult(Outcome.REFUSED, new_id())\n"
        "        await self.within_reply_limit(ctx, content)\n"
        "        return EffectResult(Outcome.DONE, new_id())\n\n"
    ) + text[end:], encoding="utf-8")
    options = package / "options.py"
    options.write_text(options.read_text(encoding="utf-8") + (
        "\nimport dataclasses\n"
        "from kazsocial.kernel.options import Status\n"
        "OPTIONS = tuple(\n"
        "    dataclasses.replace(item, status=Status.WIRED) if item.id == 'kxreply.network' else item\n"
        "    for item in OPTIONS)\n"
    ), encoding="utf-8")
    module_root = tmp_path / "copy"
    sys.path.insert(0, str(module_root))
    found = find_plugins([outside._Entry("kxreply.network", "kazsocial_kxreply_network")])
    installed = tuple(find_builtin()) + found
    said = [
        str(item) for item in problems(found[0], installed)
        if any(part in str(item) for part in (".reply:", " reply ", "within_reply_limit"))
    ]
    assert not [item for item in said if "NotWired" in item or "complete" in item], said


_DELETION_CODES = {"no_on_network_deletion", "no_sql_trigger", "does_not_fire_on_kind"}


def _storing(tmp_path: Path, package: str, columns: str, after: str = "") -> set[str]:
    """A network with one table of *columns*, no trigger and no handler."""
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    (tmp_path / package / "migrations" / "0001_sample.sql").write_text(
        "create table sample_notes (\n    id uuid primary key,\n"
        "    tenant_id uuid not null,\n    " + columns + "\n);\n" + after,
        encoding="utf-8",
    )
    kinds = tmp_path / package / "kinds.py"
    text = kinds.read_text(encoding="utf-8")
    kinds.write_text(
        text.split("async def on_network_deletion")[0]
        + "NETWORKS" + text.split("NETWORKS", 1)[1],
        encoding="utf-8",
    )
    module, installed = outside._load(tmp_path, package, "sample.network")
    return {getattr(item, "code", "") for item in problems(module, installed)} & _DELETION_CODES


@pytest.mark.parametrize("columns", [
    "state text not null check (state in ('open', 'closed'))",
    "state text not null default 'open' check (state = 'open')",
    "state varchar(8),\n    check (state in ('open', 'closed'))",
    "state text,\n    constraint sample_state check (state in ('a,b', ')'))",
    "external_id text not null, seen boolean not null",
], ids=["in-list", "equals", "table-check", "commas-in-literals", "external-id"])
def test_a_table_with_no_content_needs_no_deletion_handler(tmp_path: Path, columns: str) -> None:
    assert _storing(tmp_path, "kx_r4_meta", columns) == set()


@pytest.mark.parametrize("columns, after", [
    ("body text", ""),
    ("body jsonb", ""),
    ("state text check (state in ('open', 'closed')), body text", ""),
    ("state text check (state in ('open') or true)", ""),
    ("state text check (state in ('open') and state <> 'x')", ""),
    ("state text check (state <> 'x')", ""),
    ("state text, other text check (state in ('open'))", ""),
    ("state text[] check (state = '{}')", ""),
    ("state text check (state in ('open'))", "alter table sample_notes add column body text;"),
    (
        "state text constraint sample_state check (state in ('open'))",
        "alter table sample_notes drop constraint sample_state;",
    ),
], ids=[
    "text", "json", "beside-a-closed-one", "or", "and", "not-equal", "another-column",
    "array", "added-later", "check-dropped",
])
def test_a_table_with_content_still_needs_the_handler(
    tmp_path: Path, columns: str, after: str,
) -> None:
    found = _storing(tmp_path, "kx_r4_copy", columns, after)
    assert {"no_on_network_deletion", "no_sql_trigger"} <= found, found


def _line():
    """The LINE example's adapter module and simulator, from its own folder."""
    import sys

    folder = str(_ROOT / "examples" / "line")
    if folder not in sys.path:
        sys.path.append(folder)
    from kazsocial_line_network import simulator
    from kazsocial_line_network.adapters.network import LineNetwork

    return LineNetwork, simulator


def _received(*events: dict) -> tuple:
    import asyncio

    network, simulator = _line()
    headers, body = simulator.LineSimulator().webhook(*events)
    return asyncio.run(network().receive(headers, body))


_AT = 1_700_000_000_000
_MALFORMED = [
    ("message", "type", []),
    ("message", "type", {}),
    ("message", "replyToken", 7),
    ("message", "webhookEventId", None),
    ("message", "source", ["user"]),
]


@pytest.mark.parametrize("builder, field, value", _MALFORMED)
def test_a_wrongly_typed_line_event_is_dropped_alone(builder: str, field: str, value) -> None:
    _network_cls, simulator = _line()
    bad = getattr(simulator, builder)("made up", _AT, number=7)
    bad[field] = value
    if field == "webhookEventId":
        bad = simulator.follow(_AT, number=7)
        bad[field] = 7
    found = _received(bad, simulator.unsend("made-up-message-1", _AT))
    assert [item.kind for item in found] == ["line.unsend"], found


def test_a_line_message_in_a_mode_that_is_not_text_is_read_for_withdrawals_only() -> None:
    _network_cls, simulator = _line()
    odd = simulator.message("made up", _AT, number=7)
    odd["mode"] = ["standby"]
    found = _received(odd, simulator.unsend("made-up-message-1", _AT))
    assert [item.kind for item in found] == ["line.message", "line.unsend"], found
    assert found[0].withdrawals_only and found[0].reply_token is None, found


@pytest.mark.parametrize("value", ["1700000000000", True])
def test_a_line_message_first_sent_with_a_wrong_time_counts_as_now(value) -> None:
    from datetime import datetime, timezone

    _network_cls, simulator = _line()
    odd = simulator.message("made up", _AT, number=7)
    odd["timestamp"] = value
    before = datetime.now(timezone.utc)
    found = _received(odd, simulator.unsend("made-up-message-1", _AT))
    assert [item.kind for item in found] == ["line.message", "line.unsend"], found
    assert found[0].occurred_at >= before and not found[0].withdrawals_only, found


@pytest.mark.parametrize("value", [None, 7, ["made up"], {"a": 1}])
def test_a_line_message_whose_text_is_not_text_is_no_message(value) -> None:
    _network_cls, simulator = _line()
    bad = simulator.message("made up", _AT, number=7)
    bad["message"]["text"] = value
    assert _received(bad) == ()


def test_the_signed_line_fixture_carries_malformed_events_beside_good_ones() -> None:
    import asyncio
    import json

    network, _simulator = _line()
    from kazsocial_line_network.fixtures import SIGNED_WEBHOOK

    events = json.loads(SIGNED_WEBHOOK["body"])["events"]
    found = asyncio.run(network().receive(SIGNED_WEBHOOK["headers"], SIGNED_WEBHOOK["body"]))
    assert len(events) > len(found) == 1
    assert found[0].external_id == SIGNED_WEBHOOK["external_id"]


@pytest.mark.parametrize("field, value", [("kind", 0), ("kind", []), ("handle", False)])
def test_a_wrongly_typed_bluesky_row_is_no_item(field: str, value) -> None:
    import sys

    folder = str(_ROOT / "examples" / "bluesky")
    if folder not in sys.path:
        sys.path.append(folder)
    from kazsocial_bluesky_network.adapters.network import _readable

    row = {
        "external_account_id": "made-up-account", "external_id": "made-up-1",
        "external_user_id": "made-up-user", "text": "made up",
    }
    assert _readable(row) and _readable({**row, "kind": None})
    assert not _readable({**row, field: value})


_GUIDES = ["10-developer-guide.md", "10-developer-guide.ar.md"]


@pytest.mark.parametrize("guide", _GUIDES)
def test_every_printed_retry_refusal_can_be_raised(guide: str) -> None:
    """Each ``RefusedBeforeEffect(...)`` a guide quotes in a sentence runs as printed."""
    from datetime import datetime, timezone

    from kazsocial.kernel.errors import RefusedBeforeEffect

    text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    quoted = [
        " ".join(item.split())
        for item in re.findall(r"(?<!`)`(RefusedBeforeEffect\([^`]*\))`(?!`)", text)
    ]
    assert len(quoted) == 2, quoted
    for call in quoted:
        scope = {
            "RefusedBeforeEffect": RefusedBeforeEffect,
            "message": "Too many. كثير.", "when": datetime.now(timezone.utc),
        }
        found = eval(call, scope)  # noqa: S307 - the guide's own words
        assert isinstance(found, RefusedBeforeEffect), call
        assert str(found), call
        if "could_not_tell" in call:
            assert re.search("[A-Za-z]", str(found)) and re.search("[ء-ي]", str(found)), call


@pytest.mark.parametrize("guide", _GUIDES)
def test_the_printed_example_adds_the_network_starter(boss, guide: str, monkeypatch) -> None:  # noqa: F811
    """``add_place``, as printed, turns the starter network on with its contact address."""
    import sys

    from kazsocial import start
    from kazsocial.kernel import loader
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
    from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresTenantStore
    from kazsocial.modules.tenancy.ports import TenantKind, TenantRequest

    starter = str(_ROOT / "templates" / "network")
    monkeypatch.setattr(sys, "path", [*sys.path, starter])
    plugin = loader.find_plugins([outside._Entry("place.network", "kazsocial_place_network")])
    everything = tuple(loader.find_builtin()) + plugin
    monkeypatch.setattr(loader, "find_modules", lambda *args, **kwargs: everything)

    text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    (block,) = re.findall(r"```python database\n(.*?)```", text, re.DOTALL)
    scope: dict[str, object] = {"__name__": "guide_example"}
    exec(block, scope)

    async def ready() -> str:
        migrator = PostgresMigrator({"dsn_ref": _OWNER, "secrets": boss.vault})
        started = await start(migrator, migrator)
        tenants = PostgresTenantStore({
            "database": PostgresDatabase({"dsn_ref": _OWNER, "secrets": boss.vault}),
        })
        slug = "guide-" + uuid4().hex[:8]
        tenant = await tenants.create_tenant(TenantRequest(
            name="Guide Co", name_ar="شركة الدليل", slug=slug, kind=TenantKind.COMPANY,
            owner_email=f"{slug}@boss.example.test",
        ))
        profiles = load_registered(started.modules)
        written: list[str] = []
        apply_profile(
            profiles["profiles.company"], profiles, started.modules, started.registries,
            str(tenant.id), written.append,
        )
        await migrator.execute(written[0])
        return str(tenant.id)

    tenant = run(ready())
    scope["add_place"](boss.owner, tenant)

    async def check() -> None:
        import psycopg

        async with await psycopg.AsyncConnection.connect(boss.owner) as conn:
            await conn.execute("select set_config('kazsocial.tenant_id', %s, false)", (tenant,))
            row = await (await conn.execute(
                "select enabled from profile_modules where module_id = 'place.network'")).fetchone()
            assert row is not None and row[0] is True

    run(check())
    for name in [name for name in sys.modules if name.startswith("kazsocial_place_network")]:
        del sys.modules[name]


_STORED_SEND = (
    "        from uuid import uuid4\n"
    "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
    "        from datetime import datetime, timezone\n"
    "        import json\n"
    "        if not permit.allows(\n"
    '            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),\n'
    "            datetime.now(timezone.utc),\n"
    "        ):\n"
    "            return EffectResult(Outcome.REFUSED, uuid4())\n"
    "        async def work(session):\n"
    "            return await session.fetch_all(\n"
    '                "select access_token_ref from sample_notes where account_id = %s",\n'
    "                (account_id,))\n"
    '        rows = await self.config["database"].transaction(ctx, work)\n'
    "        if not rows:\n"
    "            return EffectResult(Outcome.REFUSED, uuid4())\n"
    '        token = await self.config["secrets"].resolve(ctx, rows[0]["access_token_ref"])\n'
    "        assert token.reveal()\n"
    '        found = await self.config["store"].get_account(ctx, account_id)\n'
    '        response = await self.config["http"].request(ctx, found.external_id)\n'
    '        sent = json.loads(response.body)["messages"][0]["id"]\n'
    "        return EffectResult(Outcome.DONE, uuid4(), external_id=sent)\n"
)
_STORED_FIXTURES = (
    'ROWS = {"sample_notes": {"access_token_ref": "00000000-0000-7000-8000-0000000000aa"}}\n'
    'HTTP_ANSWER = {"status": 200, "body": {"messages": [{"id": "made-up-sent"}]}}\n'
)
_NEEDS = '    runtime_needs = {"store": ("get_account",)}\n'


def _stored(tmp_path: Path, package: str, *, needs: str = _NEEDS) -> list:
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    (tmp_path / package / "fixtures.py").write_text(_STORED_FIXTURES, encoding="utf-8")
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, outside._PORT_FETCH, _STORED_SEND)
    adapter = tmp_path / package / "adapters" / "network.py"
    adapter.write_text(adapter.read_text(encoding="utf-8").replace(
        '    option_id = "sample.network"\n', '    option_id = "sample.network"\n' + needs,
    ), encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    return [item for item in problems(module, installed)
            if "declarations have problems" in str(item) or "reply" in str(item)]


def test_a_wired_send_completes_with_no_hook_for_the_check(tmp_path: Path) -> None:
    """Database, secrets, a lent store and a declared answer are all stood in."""
    assert _stored(tmp_path, "kx_r4_stored") == []


def test_a_service_the_adapter_never_declared_is_not_lent(tmp_path: Path) -> None:
    found = _stored(tmp_path, "kx_r4_undeclared", needs="")
    assert any("key 'store'" in str(item) for item in found), found


def test_a_raising_wired_method_names_the_key_the_file_and_the_line(tmp_path: Path) -> None:
    from kazsocial.testing.check import explain

    found = _stored(tmp_path, "kx_r4_where", needs="")
    adapter = tmp_path / "kx_r4_where" / "adapters" / "network.py"
    line = 1 + next(
        number for number, text in enumerate(adapter.read_text(encoding="utf-8").splitlines())
        if 'self.config["store"]' in text)
    said = [explain(item) for item in found if "a wired method raised" in str(item)]
    assert said, found
    for item in said:
        assert item.code == "wired_method_raised"
        for text in (item.en, item.ar):
            assert "'store'" in text and "kx_r4_where/adapters/network.py" in text, text
        assert f"line {line}" in item.en and f"السطر {line}" in item.ar, (item.en, item.ar)
        assert "fixtures.ROWS" in item.do_en and "fixtures.ROWS" in item.do_ar


def test_a_setting_with_a_maximum_and_no_default_answers_the_maximum() -> None:
    """A limit a profile sets is a number under the check, not None."""
    from types import SimpleNamespace

    from kazsocial.options.gates import StandInSettings

    reader = StandInSettings(())
    reader._default, reader._strict = {}, {}
    source = SimpleNamespace(SETTINGS=(
        SimpleNamespace(id="kx.limit", minimum=0, maximum=50),))
    import sys
    sys.modules["kx_r4_limits.settings"] = source
    sys.modules["kx_r4_limits"] = SimpleNamespace(__path__=[])
    try:
        reader._read_package("kx_r4_limits")
    finally:
        del sys.modules["kx_r4_limits.settings"], sys.modules["kx_r4_limits"]
    assert run(reader.value(None, "kx.limit")) == 50
    reader.use_strictest()
    assert run(reader.value(None, "kx.limit")) == 0


def test_only_a_network_or_channel_adapter_is_lent_anything() -> None:
    from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
    from kazsocial.options.gates import lent_stand_ins

    assert lent_stand_ins(PostgresTenantRoutes) == {}


def _whole_check(tmp_path: Path, package: str, monkeypatch, closed: bool) -> list:
    """``check`` of a sample network with no trigger; *closed* limits its text."""
    from kazsocial.kernel import loader
    from kazsocial.testing.check import check

    outside._network(tmp_path, package, trigger=True)
    if closed:
        sql = tmp_path / package / "migrations" / "0001_sample.sql"
        sql.write_text(
            sql.read_text(encoding="utf-8")
            + "alter table sample_notes add check (body in ('', 'seen'));\n",
            encoding="utf-8",
        )
    module, _installed = outside._load(tmp_path, package, "sample.network")
    monkeypatch.setattr(loader, "find_plugins", lambda eps=None: (module,))
    return [item for item in check(["sample.network"])
            if item.code in ("no_sql_trigger", "no_on_network_deletion",
                             "does_not_fire_on_kind")]


def test_a_module_with_no_copy_is_not_asked_for_a_trigger(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    found = _whole_check(tmp_path, "kx_r4_nocopy", monkeypatch, closed=True)
    said = capsys.readouterr().out
    assert found == [], (found, said)
    assert "No table of sample.network holds a copy" in said and "لا جدول في" in said, said
    assert "Deletion behaviour proved" not in said, said


def test_a_module_with_a_copy_and_no_trigger_is_still_refused(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    found = _whole_check(tmp_path, "kx_r4_copy", monkeypatch, closed=False)
    assert any(item.code == "no_sql_trigger" for item in found), found
    assert "Deletion behaviour proved" not in capsys.readouterr().out


def _new_module(*args: str) -> tuple[int, str]:
    import subprocess
    import sys

    done = subprocess.run(
        [sys.executable, str(_ROOT / "scripts" / "new_module.py"), *args],
        capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=120,
    )
    return done.returncode, done.stdout + done.stderr


@pytest.mark.parametrize("kind,name,prefix,owner", [
    ("network", "whatsapp", "", "networks.whatsapp"),
    ("network", "wacloud", "whatsapp.", "networks.whatsapp"),
    ("network", "wacloud", "conversations.", "conversations"),
    ("network", "slack", "", "slack.channel"),
    ("network", "bluesky", "mine.", "bluesky.network"),
])
def test_a_taken_name_or_prefix_is_refused_and_named(
    tmp_path: Path, kind: str, name: str, prefix: str, owner: str,
) -> None:
    dest = tmp_path / "copy"
    code, said = _new_module(
        kind, name, "--title-ar", "نهر", "--into", str(dest),
        *(("--prefix", prefix) if prefix else ()))
    assert code != 0 and not dest.exists(), said
    assert owner in said and "--prefix" in said and "تملكه الوحدة" in said, said


@pytest.mark.parametrize("guide", ["10-developer-guide.md", "10-developer-guide.ar.md"])
def test_the_printed_command_lists_what_is_taken(guide: str) -> None:
    text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    line = "python scripts/new_module.py --taken"
    assert line in text and "`--into`" in text
    code, said = _new_module(*line.split()[2:])
    assert code == 0, said
    assert "networks.whatsapp" in said and "whatsapp." in said and "slack.channel" in said, said


@pytest.mark.parametrize("guide", ["10-developer-guide.md", "10-developer-guide.ar.md"])
def test_the_printed_private_flow_sends_the_private_action(guide: str) -> None:
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.modules.flows.services.loop import _NETWORK_ACTION

    text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    blocks = [block for block in re.findall(r"```python\n(.*?)```", text, re.DOTALL)
              if 'action_id="flows.send_private"' in block]
    assert len(blocks) == 1 and find_builtin(), guide
    names: dict[str, object] = {}
    exec(blocks[0], names)  # noqa: S102 - the guide's own block, as printed
    flow = names["flow"]
    assert _NETWORK_ACTION[flow.action_id] == "conversations.send_private"
    assert flow.interaction_kind == "place.private_note"
    for said in ("flows.visibility", "conv_interactions.text", "text_expires_at",
                 "EventEffect.DELETES", "conv_network_deletions"):
        assert said in text, said


@pytest.mark.parametrize(("sql", "found"), [
    ("select state from t_rows where id = %s", {"state": "sent"}),
    ("select t.state as now from t_rows t", {"state": "sent", "now": "sent"}),
    ("select * from t_rows", {"state": "sent"}),
    ("update t_rows set state = %s returning state", {"state": "sent"}),
    ("select state, external_id from t_rows", None),
    ("select external_id\nfrom t_rows", None),
    ("insert into t_rows (state) values (%s) returning id", None),
    ("select state from t_other", None),
    ("select 1 from t_rows", {"state": "sent"}),
    ("select coalesce(other, third, state) from t_rows", {"state": "sent"}),
])
def test_the_stand_in_database_never_answers_half_a_row(sql: str, found: object) -> None:
    """A real row holds every column asked for. A row that ROWS gives in part is not found."""
    import asyncio

    from kazsocial.options.gates import _StandInSession

    session = _StandInSession({"t_rows": {"state": "sent"}})
    assert asyncio.run(session.fetch_one(sql)) == found
    assert asyncio.run(session.fetch_all(sql)) == ([] if found is None else [found])
