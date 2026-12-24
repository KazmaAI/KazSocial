"""Round 9, the module check (docs/progress-round9-check.md).

Each test is a faulty module the check used to accept, or a correct one it must
not refuse. Every platform here is made up.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import test_outside_conformance as outside
from test_round5_check import _codes, _hooked
from test_round7_check import _ACCOUNT, _SEED, _TENANT, _database, _fresh, _table
from test_round8_inlet import _PAGE, _polls

# -- who a signed delivery is for ---------------------------------------------

_ITEMS = """        def item(account, external, kind='sample.private_note'):
            return ReceivedInteraction(
                network=NetworkId('sample.network'), external_account_id=account,
                kind=kind, external_id=external, external_user_id='made-up-user',
                visibility=Visibility.PRIVATE, occurred_at=datetime.now(timezone.utc),
                text='made up',
            )

"""
_REFUSALS = {"signed_event_not_stored", "another_accounts_secret_was_accepted"}


def _note() -> str:
    from kazsocial.testing.binding import webhook_note

    return webhook_note("sample.network")


@pytest.mark.parametrize("label, items", [
    ("alone", "return (item('', 'made-up-1'),)"),
    ("beside", "return (item('harbour-account', 'made-up-1'), item('', 'made-up-2'))"),
])
def test_an_unnamed_message_is_said_to_be_unproved(tmp_path: Path, label, items) -> None:
    found = _hooked(tmp_path, f"kx_r9_{label}", items=_ITEMS + f"        {items}\n")
    assert not _codes(found) & _REFUSALS, found
    assert "not proved" in _note() and "لم يثبت" in _note(), _note()


def test_a_fixture_for_two_accounts_is_judged_item_by_item(tmp_path: Path) -> None:
    items = (
        "return (item('harbour-account', 'made-up-1'), "
        "item('harbour-account-other', 'made-up-2'))"
    )
    found = _hooked(tmp_path, "kx_r9_both", items=_ITEMS + f"        {items}\n")
    assert not _codes(found) & _REFUSALS, found
    assert _note() == ""


def test_a_report_that_only_takes_away_may_name_no_account(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = outside._wire_methods

    def wired(root: Path, package: str, methods: tuple[str, ...]) -> None:
        real(root, package, methods)
        adapter = root / package / "adapters" / "network.py"
        text = adapter.read_text(encoding="utf-8").replace(
            '    option_id = "sample.network"\n',
            '    option_id = "sample.network"\n'
            '    EVENT_EFFECTS = {"sample.gone": EventEffect.DELETES_PERSON}\n',
        ).replace(
            "class SampleNetwork",
            "from kazsocial.modules.conversations.ports import EventEffect\n\n\n"
            "class SampleNetwork",
        )
        adapter.write_text(text, encoding="utf-8")

    monkeypatch.setattr(outside, "_wire_methods", wired)
    items = "return (item('harbour-account', 'made-up-1'), item('', 'made-up-2', 'sample.gone'))"
    found = _hooked(tmp_path, "kx_r9_takes", items=_ITEMS + f"        {items}\n")
    assert not _codes(found) & (_REFUSALS | {"event_effect"}), found
    assert _note() == ""


# -- polling ------------------------------------------------------------------

#: Raises NotWired when there is no cursor yet.
_NO_FIRST = _PAGE + """        if cursor is None:
            from kazsocial.kernel.errors import not_wired
            not_wired(self.option_id)
        return page(queue[after:], str(len(queue)))
"""


def test_a_wired_first_poll_that_raises_notwired_is_refused(tmp_path: Path) -> None:
    found = _polls(tmp_path, "kx_r9_first", _NO_FIRST)
    assert any("did not complete" in item for item in found), found


@pytest.mark.parametrize("name", ["CredentialsRefused", "ConsentWithdrawn"])
def test_an_intake_that_loses_its_sign_in_is_reported(tmp_path: Path, name: str) -> None:
    fetch = (
        f"        from kazsocial.kernel.errors import {name}\n"
        f"        raise {name}('made up')\n"
    )
    found = _polls(tmp_path, f"kx_r9_{name.lower()}", fetch)
    assert any("did not complete" in item and name in item for item in found), found


def test_the_sign_in_stand_in_takes_what_the_port_takes() -> None:
    import inspect

    from kazsocial.modules.conversations.ports import ConversationStorePort
    from kazsocial.testing.binding import _Conversations

    def shape(function: object) -> list:
        return [
            (item.name, item.kind, item.default)
            for item in inspect.signature(function).parameters.values()
        ]

    assert shape(_Conversations.require_sign_in) == shape(ConversationStorePort.require_sign_in)


def test_a_stream_network_is_not_blamed_for_the_hosts_refusal(tmp_path: Path) -> None:
    from kazsocial.testing.network import problems

    outside._network(tmp_path, "kx_r9_stream")
    outside._wire(tmp_path, "kx_r9_stream")
    outside._bodies(
        tmp_path, "kx_r9_stream",
        "        from kazsocial.modules.conversations.ports import FetchResult\n"
        "        return FetchResult((), None)\n",
        outside._PORT_REPLY,
    )
    kinds = tmp_path / "kx_r9_stream" / "kinds.py"
    text = kinds.read_text(encoding="utf-8")
    assert 'INTAKE = "polling"' in text
    kinds.write_text(text.replace('INTAKE = "polling"', 'INTAKE = "stream"'), encoding="utf-8")
    module, installed = outside._load(tmp_path, "kx_r9_stream", "sample.network")
    found = [str(item) for item in problems(module, installed)]
    assert not any("intake did not complete" in item for item in found), found


def test_a_second_arrival_with_the_first_ones_id_is_not_taken_as_read(tmp_path: Path) -> None:
    """The id repeats, so only what each poll itself stored can prove it."""
    from kazsocial.testing.network import problems

    package = "kx_r9_repeat"
    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    adapter = tmp_path / package / "adapters" / "network.py"
    #: Reads the first message that ever arrives, and no later one.
    fetch = _PAGE + """        found = list(queue)
        queue.clear()
        if self.config["sample_read"]:
            found = []
        self.config["sample_read"].extend(found)
        return page(found, None)
"""
    outside._bodies(tmp_path, package, fetch, outside._PORT_REPLY)
    marker = "    async def fetch_new(self, ctx, account_id, cursor):\n"
    hook = """    @classmethod
    def for_check(cls):
        queue = []

        def arrive(account):
            queue.append((account, "m1"))
            return "m1"

        return {"sample_queue": queue, "sample_read": [], "message_arrives": arrive}

"""
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace(marker, hook + marker), encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    found = list(problems(module, installed))
    assert "first_poll_lost_a_message" in _codes(found), found


# -- the port's return type ---------------------------------------------------


def test_an_override_cannot_change_what_a_card_send_returns() -> None:
    from kazsocial.kernel.base import Adapter
    from kazsocial.modules.channels.ports import ChannelPort, SentMessage
    from kazsocial.options.gates import _wired_result_problems

    class Desk(Adapter, ChannelPort):
        async def send_card(self, ctx, connection, chat_id, card) -> None:
            return None

    assert _wired_result_problems("desk", "send_card", Desk, None) == [
        "desk.send_card: a wired method returned nothing, not SentMessage"]
    assert _wired_result_problems(
        "desk", "send_card", Desk, SentMessage(external_id="made-up", chat_id="c")) == []


def test_a_tuple_of_something_else_is_refused() -> None:
    from kazsocial.kernel.base import Adapter
    from kazsocial.modules.conversations.ports import NetworkPort
    from kazsocial.options.gates import _wired_result_problems

    class Net(Adapter, NetworkPort):
        pass

    assert _wired_result_problems("net", "floors", Net, ()) == []
    assert _wired_result_problems("net", "floors", Net, (object(),)) == [
        "net.floors: a wired method returned tuple, not tuple[NetworkFloor, ...]"]


# -- the deletion proof reads rows --------------------------------------------


def _proof(tmp_path: Path, sql: str) -> tuple[list, list]:
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest
    from kazsocial.testing.deletion import prove_deletion

    _fresh(_SEED, sql)
    module = ModuleInfo(ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), "sample_network", tmp_path, builtin=False)
    unproved: list[str] = []
    found = prove_deletion(
        _database, module, _TENANT, _ACCOUNT, tables=("kx_copy",), unproved=unproved)
    return found, unproved


def _guard(insert: str) -> str:
    """The sample table, doing *insert* to a new row under a tombstone."""
    return _table().replace(
        "NEW.body = '';",
        f"if TG_OP = 'INSERT' then {insert} else NEW.body = ''; end if;")


def test_a_guard_that_drops_the_row_is_a_refusal(tmp_path: Path) -> None:
    assert _proof(tmp_path, _guard("return null;")) == ([], [])


def test_words_on_two_lines_are_not_a_dropped_row(tmp_path: Path) -> None:
    found, _unproved = _proof(tmp_path, _guard("NEW.body = E'kept\\nwords';"))
    assert [item.code for item in found] == ["accepted_text"], found


def test_a_one_character_id_column_is_proved_without_chance(tmp_path: Path) -> None:
    sql = _table(external="varchar(1)").replace("'seed');", "'s');")
    assert _proof(tmp_path, sql) == ([], [])


def test_ids_that_no_longer_fit_are_said_not_repeated() -> None:
    import itertools

    from kazsocial.testing import deletion

    deletion._ids = itertools.count(1)
    made = [deletion._made_id("obj", 1) for _ in range(35)]
    assert len(set(made)) == 35
    with pytest.raises(deletion._Narrow):
        deletion._made_id("obj", 1)
