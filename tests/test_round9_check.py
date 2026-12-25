"""Round 9, the module check (docs/progress-round9-check.md).

Each test is a faulty module the check used to accept, or a correct one it must
not refuse. Every platform here is made up.
"""

from __future__ import annotations

import itertools
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_outside_conformance as outside
from kazsocial.testing import binding
from test_round5_check import _SECRET, _codes, _hooked, _templated
from test_round7_check import _ACCOUNT, _SEED, _TENANT, _database, _fresh, _table
from test_round8_inlet import _FROM_NOW, _NO_CURSOR, _PAGE, _polls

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
    # A module that reads no account's own secret lets the second item in too.
    faulty = _hooked(
        tmp_path, "kx_r9_both_bad", items=_ITEMS + f"        {items}\n",
        secret=f"        secret = {_SECRET!r}\n",
    )
    said = [str(x) for x in faulty if x.code == "another_accounts_secret_was_accepted"]
    assert said and "made-up-2" in said[0], faulty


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
    stores: list = []
    made = binding._Hooked.__init__

    def kept(self, accounts: tuple, registries: object) -> None:
        made(self, accounts, registries)
        stores.append(self)

    monkeypatch.setattr(binding._Hooked, "__init__", kept)
    items = "return (item('harbour-account', 'made-up-1'), item('', 'made-up-2', 'sample.gone'))"
    found = _hooked(tmp_path, "kx_r9_takes", items=_ITEMS + f"        {items}\n")
    assert not _codes(found) & (_REFUSALS | {"event_effect"}), found
    assert _note() == ""
    #: Which of the two accounts the report reached, in each delivery.
    reached = [
        [item.id == store.accounts[0].id for item in store.accounts
         if (item.id, "made-up-2") in store.stored]
        for store in stores
    ]
    assert reached == [[True], [False]], reached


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
    adapter = tmp_path / "kx_r9_stream" / "adapters" / "network.py"
    said = adapter.read_text(encoding="utf-8")
    assert "{'intake': 'polling'}" in said
    adapter.write_text(
        said.replace("{'intake': 'polling'}", "{'intake': 'stream'}"), encoding="utf-8")
    module, installed = outside._load(tmp_path, "kx_r9_stream", "sample.network")
    found = list(problems(module, installed))
    assert not _codes(found) & {"intake_did_not_complete", "does_not_match_intake"}, found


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

    assert _wired_result_problems("net", "deletions", Net, ()) == []
    assert _wired_result_problems("net", "deletions", Net, (object(),)) == [
        "net.deletions: a wired method returned tuple, not tuple[NetworkDeletion, ...]"]


# -- the deletion proof reads rows --------------------------------------------


def _sample(tmp_path: Path):
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest

    return ModuleInfo(ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), "sample_network", tmp_path, builtin=False)


def _verbose(statement: str) -> str:
    """As the check's own psql reports an error: with its SQLSTATE and where it was raised."""
    return _database("\\set VERBOSITY verbose\n" + statement)


def _proof(tmp_path: Path, sql: str, run=_database) -> tuple[list, list]:
    from kazsocial.testing.deletion import prove_deletion

    _fresh(_SEED, sql)
    unproved: list[str] = []
    found = prove_deletion(
        run, _sample(tmp_path), _TENANT, _ACCOUNT, tables=("kx_copy",), unproved=unproved)
    return found, unproved


def _guard(insert: str) -> str:
    """The sample table, doing *insert* to a new row under a tombstone."""
    return _table().replace(
        "NEW.body = '';",
        f"if TG_OP = 'INSERT' then {insert} else NEW.body = ''; end if;")


def test_a_guard_that_drops_the_row_is_a_refusal(tmp_path: Path) -> None:
    assert _proof(tmp_path, _guard("return null;")) == ([], [])


def test_words_on_two_lines_are_read_as_written(tmp_path: Path) -> None:
    from kazsocial.testing.deletion import _read, _Type

    del tmp_path
    _fresh(_SEED, _table())
    row = "00000000-0000-7000-8000-0000000000d1"
    _database(f"update kx_copy set body = E'kept\\\\ \\nwords\\r' where id = '{row}';")
    assert _read(_database, "kx_copy", "body", row, _Type("text")) == "kept\\ \nwords\r"


def test_a_one_character_id_column_is_proved_without_chance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial.testing import deletion

    numbers = itertools.count(1)
    monkeypatch.setattr(deletion, "uuid", SimpleNamespace(
        uuid4=lambda: uuid.UUID(int=next(numbers)), UUID=uuid.UUID))
    sql = _table(external="varchar(1)").replace("'seed');", "'s');")
    assert _proof(tmp_path, sql) == ([], [])


def test_ids_that_no_longer_fit_are_said_and_never_proved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial.testing import deletion

    count = itertools.count
    monkeypatch.setattr(deletion, "itertools", SimpleNamespace(count=lambda start=1: count(36)))
    sql = _table(external="varchar(1)").replace("'seed');", "'s');")
    found, unproved = _proof(tmp_path, sql)
    assert found == [] and len(unproved) == 1 and "kx_copy" in unproved[0], (found, unproved)
    # A caller that collects nothing is still not told that it was proved.
    module = _sample(tmp_path)
    said = deletion.prove_deletion(_database, module, _TENANT, _ACCOUNT, tables=("kx_copy",))
    assert len(said) == 1 and "not proved" in said[0], said


def test_a_proof_beside_another_one_keeps_its_own_numbers(tmp_path: Path) -> None:
    from kazsocial.testing import deletion

    _fresh(_SEED, _table(external="varchar(1)").replace("'seed');", "'s');"))
    module = _sample(tmp_path)

    def run(statement: str) -> str:
        # Another proof starts between any two statements of this one.
        deletion.prove_deletion(_database, module, _TENANT, _ACCOUNT, tables=())
        return _database(statement)

    assert deletion.prove_deletion(run, module, _TENANT, _ACCOUNT, tables=("kx_copy",)) == []


def _keyed(column: str, key: str) -> str:
    """The sample table with one more column and a unique key over it."""
    text = "    body text not null default ''\n"
    assert text in _table()
    return _table().replace(text, f"    body text not null default '',\n    {column},\n    {key}\n")


def _unproved_for(result: tuple[list, list], code: str) -> None:
    found, unproved = result
    assert found == [] and len(unproved) == 1, result
    assert "not proved" in unproved[0] and "لم يثبت" in unproved[0], unproved
    assert code in unproved[0] and "fixtures.ROWS" in unproved[0], unproved


@pytest.mark.parametrize("column, key", [
    # A closed value the check cannot make another of.
    ("slot varchar(1) not null default 'u' check (slot = 'u')",
     "unique (tenant_id, account_id, external_id, slot)"),
    # A number with no room past the row already there.
    ("seq integer not null default 1000000000 check (seq between 0 and 1000000000)",
     "unique (tenant_id, seq)"),
], ids=["closed", "bounded"])
def test_a_row_of_the_proofs_own_that_a_constraint_refuses_is_not_blamed(
    tmp_path: Path, column: str, key: str,
) -> None:
    _unproved_for(_proof(tmp_path, _keyed(column, key), _verbose), "23514")


@pytest.mark.parametrize("insert, code", [
    # The guard breaks a constraint of the table: nothing says it guards.
    ("NEW.body = NULL;", "23502"),
    # A trigger that refuses with a constraint's own code cannot be told apart.
    ("raise exception using errcode = 'check_violation';", "23514"),
])
def test_a_constraint_under_a_tombstone_is_not_proof(
    tmp_path: Path, insert: str, code: str,
) -> None:
    _unproved_for(_proof(tmp_path, _guard(insert), _verbose), code)


@pytest.mark.parametrize("insert", [
    "raise exception 'no';",
    "raise exception using errcode = 'insufficient_privilege';",
], ids=["plain", "own-code"])
def test_a_triggers_raise_is_protection(tmp_path: Path, insert: str) -> None:
    assert _proof(tmp_path, _guard(insert), _verbose) == ([], [])


def test_a_duplicate_of_a_stored_copy_may_be_refused_by_its_own_key(tmp_path: Path) -> None:
    # The guard clears the words and lets the row on, so the key itself is asked.
    sql = _table().replace(
        "    body text not null default ''\n",
        "    body text not null default '',\n    unique (account_id, external_id)\n")
    assert _proof(tmp_path, sql, _verbose) == ([], [])


@pytest.mark.parametrize("column, key", [
    ("seq integer not null default 1 check (seq > 0)", "unique (tenant_id, seq) include (id)"),
    ("revision integer not null default 1 check (revision > 0)",
     "unique (tenant_id, external_id, revision)"),
], ids=["include", "revision"])
def test_a_number_in_a_key_is_made_new(tmp_path: Path, column: str, key: str) -> None:
    assert _proof(tmp_path, _keyed(column, key), _verbose) == ([], [])


@pytest.mark.parametrize("folder, network", [
    ("templates/network/kazsocial_place_network", "place.network"),
    ("examples/mastodon/kazsocial_mastodon_network", "mastodon.network"),
])
def test_the_starter_and_mastodon_stay_proved_under_the_rule(folder: str, network: str) -> None:
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest
    from kazsocial.testing.deletion import content_tables, prove_deletion

    root = Path(__file__).resolve().parents[1] / folder
    _fresh(_SEED, *(
        path.read_text(encoding="utf-8") for path in sorted((root / "migrations").glob("*.sql"))))
    module = ModuleInfo(ModuleManifest(
        id=network, version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), root.name, root, builtin=False)
    tables = content_tables(_verbose, module)
    assert tables, "no content table was read"
    for table, _columns in tables:
        _database(
            f"insert into {table} (id, tenant_id, account_id, external_id) values "
            f"('00000000-0000-7000-8000-0000000000d1', '{_TENANT}', '{_ACCOUNT}', 'seed');")
    unproved: list[str] = []
    assert prove_deletion(_verbose, module, _TENANT, _ACCOUNT, unproved=unproved) == []
    assert unproved == []


def test_the_checks_psql_keeps_the_sqlstate_and_where_it_was_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial.testing import check

    ran: list = []
    stderr = (
        "psql:<stdin>:1: ERROR:  P0001: no\nDETAIL:  " + "y" * 3000
        + "\nLOCATION:  exec_stmt_raise, pl_exec.c:1\n"
    )

    def run(command: list, **kwargs: object) -> object:
        ran.extend(command)
        return SimpleNamespace(returncode=3, stdout=b"", stderr=stderr.encode())

    monkeypatch.setitem(check._state, "container", "made-up")
    monkeypatch.setattr(check.subprocess, "run", run)
    with pytest.raises(RuntimeError) as caught:
        check._psql("made_up", "select 1;")
    said = str(caught.value)
    assert "ERROR:  P0001: no" in said and "exec_stmt_raise" in said, said
    assert "VERBOSITY=verbose" in ran


def test_no_answer_while_the_tables_are_read_is_not_the_migrations_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    from kazsocial.testing import check

    def silent(database: str, sql: str) -> str:
        raise check._NoAnswer("server closed the connection unexpectedly")

    monkeypatch.setattr(check, "_kind", lambda module: "network")
    monkeypatch.setattr(check, "_organisation_tables", lambda module: ["kx_copy"])
    monkeypatch.setattr(check, "_actual", lambda module: [])
    monkeypatch.setattr(check, "_psql", silent)
    monkeypatch.setitem(check._state, "proved", set())
    assert check._prove([_sample(tmp_path)]) == []
    said = capsys.readouterr().out
    assert "not proved" in said and "لم يثبت" in said, said
    assert not check._state["proved"]


def test_a_signed_intake_that_cannot_be_exercised_is_said(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    from types import MappingProxyType

    monkeypatch.setattr(binding, "_signed_fixture", lambda cls: {"secret": "made up"})
    monkeypatch.setattr(binding, "_method_is_wired", lambda *args: True)
    adapter = SimpleNamespace(config=MappingProxyType({}))
    registry = SimpleNamespace(intake=lambda network_id: "webhook")
    out: list[str] = []
    asyncio.run(binding._signed_intake(None, None, registry, adapter, "sample.network", out))
    assert out == []
    assert "not proved" in _note() and "لم يثبت" in _note(), _note()


def test_an_any_that_stays_a_string_is_not_judged() -> None:
    from kazsocial.kernel.base import Adapter, Port
    from kazsocial.options.gates import _wired_result_problems

    class Odd(Port):
        async def odd(self, ctx: Nowhere) -> Any:  # noqa: F821 - resolved nowhere
            ...

    class Thing(Adapter, Odd):
        async def odd(self, ctx) -> str:
            return "made up"

    assert _wired_result_problems("thing", "odd", Thing, 7) == []


def test_a_copy_kept_under_another_row_id_is_found(tmp_path: Path) -> None:
    sql = _guard("NEW.id = gen_random_uuid();").replace(
        "    body text not null default ''\n",
        "    body text not null default '',\n    unique (account_id, external_id)\n")
    found, _unproved = _proof(tmp_path, sql, _verbose)
    assert [item.code for item in found] == ["accepted_text"], found


def test_a_unique_date_and_number_are_counted_past_the_row_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial.testing import deletion

    # A draw that lands on the seeded row, which chance can do.
    real = deletion._typed_token
    there = {"date": "2020-06-01", "int2": "7"}
    monkeypatch.setattr(deletion, "_typed_token", lambda udt: there.get(udt) or real(udt))
    sql = _keyed("day date not null default '2020-06-01' unique",
                 "num int2 not null default 7 unique")
    assert _proof(tmp_path, sql) == ([], [])


# -- an answer the database never gave ----------------------------------------


def test_a_statement_with_no_answer_leaves_the_table_unproved(tmp_path: Path) -> None:
    from kazsocial.testing import deletion

    _fresh(_SEED, _table())
    deleted: list[str] = []

    def run(statement: str) -> str:
        if deleted and statement.startswith("insert into kx_copy"):
            raise deletion.Unanswered("server closed the connection unexpectedly")
        if statement.startswith("insert into conv_network_deletions") and "'deleted'" in statement:
            deleted.append(statement)
        return _database(statement)

    unproved: list[str] = []
    found = deletion.prove_deletion(
        run, _sample(tmp_path), _TENANT, _ACCOUNT, tables=("kx_copy",), unproved=unproved)
    assert found == [] and len(unproved) == 1 and "kx_copy" in unproved[0], (found, unproved)


@pytest.mark.parametrize("stderr, answered", [
    ("psql:<stdin>:1: ERROR:  duplicate key value\n", True),
    ("server closed the connection unexpectedly\n", False),
    ("Error response from daemon: container is not running\n", False),
])
def test_only_an_sql_error_is_taken_as_the_databases_answer(
    monkeypatch: pytest.MonkeyPatch, stderr: str, answered: bool,
) -> None:
    from kazsocial.testing import check

    monkeypatch.setitem(check._state, "container", "made-up")
    monkeypatch.setattr(check.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
        returncode=2, stdout=b"", stderr=stderr.encode()))
    with pytest.raises(RuntimeError) as caught:
        check._psql("made_up", "select 1;")
    assert isinstance(caught.value, check._NoAnswer) is not answered


# -- the second attack on the contract stage ----------------------------------


def test_a_sign_in_refused_at_the_strictest_setting_is_reported(tmp_path: Path) -> None:
    from kazsocial.testing.binding import network_runtime_problems

    package = "kx_r9_strict"
    fetch = (
        "        from kazsocial.kernel.errors import CredentialsRefused\n"
        "        limit = await self.config['settings'].value(ctx, 'sample.reply.max_chars')\n"
        "        if limit < 500:\n"
        "            raise CredentialsRefused('made up')\n"
    ) + outside._PORT_FETCH
    outside._network(tmp_path, package)
    outside._wire_methods(tmp_path, package, ("fetch_new", "reply"))
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, fetch, outside._PORT_REPLY)
    (tmp_path / package / "settings.py").write_text(
        "from types import SimpleNamespace\n"
        "from kazsocial.kernel.i18n import Bilingual\n"
        "SETTINGS = (SimpleNamespace(id='sample.reply.max_chars', default=500, "
        "title=Bilingual('Limit', 'حد'), minimum=1, maximum=500),)\n", encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    found = network_runtime_problems(module, installed)
    assert any("CredentialsRefused" in item for item in found), found


def _with_method(monkeypatch: pytest.MonkeyPatch, method: str) -> None:
    """Every outside network written from here has *method* too."""
    real = outside._wire_methods

    def wired(root: Path, package: str, methods: tuple[str, ...]) -> None:
        real(root, package, methods)
        adapter = root / package / "adapters" / "network.py"
        text = adapter.read_text(encoding="utf-8")
        mark = '    option_id = "sample.network"\n'
        assert mark in text
        adapter.write_text(text.replace(mark, mark + "\n" + method), encoding="utf-8")

    monkeypatch.setattr(outside, "_wire_methods", wired)


def test_an_adapter_that_keeps_its_receive_is_watched_without_assignment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _with_method(monkeypatch, (
        "    def __setattr__(self, name, value):\n"
        "        if name == 'receive':\n"
        "            raise AttributeError('receive is fixed')\n"
        "        object.__setattr__(self, name, value)\n"
    ))
    items = "return (item('harbour-account', 'made-up-1'), item('', 'made-up-2'))"
    found = _hooked(tmp_path, "kx_r9_fixed", items=_ITEMS + f"        {items}\n")
    assert not _codes(found) & _REFUSALS, found
    assert "made-up-2" in _note(), _note()


def test_a_signed_delivery_that_is_asked_again_is_not_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _with_method(monkeypatch, (
        "    async def answer_delivery(self, headers, body):\n"
        "        if b'made-up' in bytes(body):\n"
        "            from kazsocial.kernel.errors import not_wired\n"
        "            not_wired(self.option_id)\n"
        "        return None\n"
    ))
    found = _hooked(tmp_path, "kx_r9_again")
    said = [str(item) for item in found if item.code == "intake_did_not_complete"]
    assert said and "503" in said[0], found


def test_an_arrival_id_that_repeats_is_said_to_be_unproved(tmp_path: Path) -> None:
    from kazsocial.testing.binding import repeated_arrival_note

    assert _polls(tmp_path, "kx_r9_same", _NO_CURSOR) == []
    said = repeated_arrival_note("sample.network")
    assert "not proved" in said and "لم يثبت" in said, said
    assert _polls(tmp_path, "kx_r9_new", _FROM_NOW) == []
    assert repeated_arrival_note("sample.network") == ""


def test_each_send_that_should_pass_has_its_own_permit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = outside._load

    def load(root: Path, package: str, module_id: str):
        adapter = root / package / "adapters" / "network.py"
        text = adapter.read_text(encoding="utf-8")
        mark = "        if content.template_id is not None:\n"
        assert mark in text
        adapter.write_text(text.replace(mark, (
            "        seen = self.config.setdefault('sample_seen', [])\n"
            "        if any(item is permit for item in seen):\n"
            "            raise RefusedBeforeEffect('used once', reason='permit')\n"
            "        seen.append(permit)\n"
        ) + mark), encoding="utf-8")
        return real(root, package, module_id)

    monkeypatch.setattr(outside, "_load", load)
    found = _templated(tmp_path, "kx_r9_permit", checks=True)
    assert not [item for item in found if "template" in str(item) or "send_private" in str(item)], (
        found)


@pytest.mark.parametrize("kind", ["any", "protocol"])
def test_a_port_return_that_cannot_be_tested_is_not_judged(kind: str) -> None:
    from typing import Any, Protocol

    from kazsocial.kernel.base import Adapter, Port
    from kazsocial.options.gates import _wired_result_problems

    class Shape(Protocol):
        def shape(self) -> None: ...

    expected = Any if kind == "any" else Shape

    class Odd(Port):
        async def odd(self, ctx): ...

    Odd.odd.__annotations__["return"] = expected

    class Thing(Adapter, Odd):
        async def odd(self, ctx) -> str:
            return "made up"

    assert _wired_result_problems("thing", "odd", Thing, 7) == []


def test_a_clean_result_ends_with_no_problems(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    from kazsocial.testing import check

    monkeypatch.setattr(check, "check", lambda argv: [])
    monkeypatch.setitem(check._state, "notice", "")
    assert check.main([]) == 0
    said = capsys.readouterr().out.rstrip().splitlines()
    # What was not proved is said first, so that the last line is not read as more.
    assert said[-2].startswith("Not proved: ")
    assert said[-1] == "No problems. لا مشكلات."
