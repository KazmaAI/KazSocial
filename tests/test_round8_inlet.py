"""Round 8, the inlet (docs/progress-round8-inlet.md).

One webhook address for several organisations, the deletion proof's first
insert, and the module check's first poll. Every platform here is made up.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from test_round7_check import _SEED, _database, _fresh, _prove, _table
from test_round7_inlet import _items, _org, _said, _shared, _texts, _two_organisations
import test_gap_webhook as hook
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

ROOT = Path(__file__).resolve().parents[1]


# -- 1: whose is a report at a shared address ---------------------------------


@pytest.mark.parametrize("item", [
    {"id": "m9"},
    {"id": "u1", "kind": "made.unblock", "text": ""},
], ids=["message", "unblock"])
def test_an_unnamed_report_two_organisations_could_own_reaches_neither(ready, item) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, f"r8-{item['id']}")
        reply = await _shared(first, keys, _items({"account": "", **item}))
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await _texts(ready, first) == ""
        assert await _texts(ready, second) == ""

    run(body())


def test_one_verified_account_of_all_the_organisations_takes_the_unnamed(ready) -> None:  # noqa: F811
    async def body() -> None:
        first = await _org(ready, "r8-only")
        second = await _org(ready, "r8-other", secret="another-app")
        keys = [await hook._address(first, "r8-only"), await hook._address(second, "r8-other")]
        reply = await _shared(first, keys, _items({"account": "", "id": "m1"}))
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 0)
        assert await _texts(ready, first) == "m1=my words"
        assert await _texts(ready, second) == ""

    run(body())


def test_an_unreadable_secret_elsewhere_holds_the_unnamed_back(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "r8-unread")
        await ready.migrator.execute(
            f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
            f"where tenant_id = '{second.ctx.tenant_id}'")
        reply = await _shared(first, keys, _items({"account": "", "id": "m1"}))
        assert (reply.status, reply.taken) == (503, 0)
        assert await _texts(ready, first) == ""

    run(body())


def test_a_dropped_report_is_counted_beside_one_that_reached_both(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, _second, keys = await _two_organisations(ready, "r8-count")
        reply = await _shared(first, keys, _items(
            {"account": "", "id": "d1", "kind": "made.gone", "person": "p1", "text": ""},
            {"account": "", "id": "m1"},
        ))
        assert (reply.status, reply.taken, reply.dropped) == (200, 2, 1)

    run(body())


@pytest.mark.parametrize("off", [False, True], ids=["both-connected", "one-disconnected"])
def test_a_message_to_an_account_two_organisations_hold(ready, off) -> None:  # noqa: F811
    """Both secrets prove it, so only a disconnection says whose it is."""
    async def body() -> None:
        name = f"r8-same-{off}"
        first = await _org(ready, name)
        second = await _org(ready, name)
        keys = [await hook._address(first, name), await hook._address(second, name)]
        if off:
            await ready.migrator.execute(
                "update conv_accounts set status = 'disconnected' "
                f"where tenant_id = '{second.ctx.tenant_id}'")
        reply = await _shared(first, keys, _items(_said(name, "m1")))
        assert reply.status == 200
        assert await _texts(ready, first) == ("m1=my words" if off else "")
        assert await _texts(ready, second) == ""
        assert (reply.taken, reply.dropped) == ((1, 0) if off else (0, 1))

    run(body())


# -- 5: the first insert under a tombstone ------------------------------------

_UNIQUE = "alter table kx_copy add unique (account_id, external_id);"


@pytest.mark.parametrize("sql", [
    _table(guards="d.kind <> 'deleted' or TG_OP <> 'INSERT'"),
    _table(guards="TG_OP <> 'INSERT'") + _UNIQUE,
], ids=["forgets-deleted-on-insert", "only-a-unique-constraint"])
def test_a_first_insert_that_keeps_deleted_words_is_refused(tmp_path: Path, sql) -> None:
    found = _prove(tmp_path, sql)
    assert any("accepted an insert" in item for item in found), found


@pytest.mark.parametrize("sql", [
    _table() + _UNIQUE,
    _table(external="varchar(12)") + _UNIQUE + "alter table kx_copy add unique (body, id);",
], ids=["unique-external", "unique-words"])
def test_a_correct_module_with_unique_columns_passes(tmp_path: Path, sql) -> None:
    assert _prove(tmp_path, sql) == []


def test_the_bluesky_example_passes_the_first_insert() -> None:
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest
    from kazsocial.testing.deletion import content_tables, prove_deletion
    from test_round7_check import _ACCOUNT, _TENANT

    root = ROOT / "examples" / "bluesky" / "kazsocial_bluesky_network"
    _fresh(_SEED, *(
        path.read_text(encoding="utf-8") for path in sorted((root / "migrations").glob("*.sql"))))
    module = ModuleInfo(ModuleManifest(
        id="bluesky.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), root.name, root, builtin=False)
    for table, _columns in content_tables(_database, module):
        _database(
            f"insert into {table} (id, tenant_id, account_id, external_id) values "
            f"('00000000-0000-7000-8000-0000000000d1', '{_TENANT}', '{_ACCOUNT}', 'seed');")
    assert prove_deletion(_database, module, _TENANT, _ACCOUNT) == []


# -- 8: the first poll --------------------------------------------------------

_ARRIVES = '''
    @classmethod
    def for_check(cls):
        queue = []

        def arrive(account):
            queue.append((account, "m%d" % (len(queue) + 1)))
            return queue[-1][1]

        return {"sample_queue": queue, "message_arrives": arrive}
'''

_PAGE = '''
        from datetime import datetime, timezone
        from kazsocial.modules.conversations.ports import (
            FetchResult, NetworkId, ReceivedInteraction, Visibility,
        )
        queue = self.config.get("sample_queue", [])
        after = int(cursor) if str(cursor).isdigit() else 0

        def page(rows, at):
            return FetchResult(tuple(ReceivedInteraction(
                network=NetworkId("sample.network"), external_account_id=account,
                kind="conversations.mention", external_id=external, external_user_id="u",
                occurred_at=datetime.now(timezone.utc), visibility=Visibility.PUBLIC, text="hi",
            ) for account, external in rows), at)

'''

#: Returns nothing and no cursor on a first poll: every poll is a first one.
_LOSES_ALL = _PAGE + '''        if cursor is None:
            return page((), None)
        return page(queue[after:], str(len(queue)))
'''
#: Forgets its cursor when a poll finds nothing.
_FORGETS = _PAGE + '''        if cursor is None:
            return page((), str(len(queue)))
        found = queue[after:]
        return page(found, str(len(queue)) if found else None)
'''
_FROM_NOW = _PAGE + '''        if cursor is None:
            return page((), str(len(queue)))
        return page(queue[after:], str(len(queue)))
'''
#: The platform keeps its own place: no cursor is needed, and none is made.
_NO_CURSOR = _PAGE + '''        found = list(queue)
        queue.clear()
        return page(found, None)
'''


def _polls(tmp_path: Path, package: str, fetch: str, *, hook_: bool = True) -> list[str]:
    import test_outside_conformance as outside
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    adapter = tmp_path / package / "adapters" / "network.py"
    outside._bodies(tmp_path, package, fetch, outside._PORT_REPLY)
    text = adapter.read_text(encoding="utf-8")
    if hook_:
        marker = "    async def fetch_new(self, ctx, account_id, cursor):\n"
        assert marker in text
        adapter.write_text(text.replace(marker, _ARRIVES + "\n" + marker), encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    return [
        str(item) for item in problems(module, installed)
        if getattr(item, "code", "") in ("first_poll_lost_a_message", "intake_did_not_complete")
    ]


@pytest.mark.parametrize("fetch, label", [(_LOSES_ALL, "loses"), (_FORGETS, "forgets")])
def test_a_poll_that_loses_a_message_is_refused(tmp_path: Path, fetch, label) -> None:
    found = _polls(tmp_path, f"kx_r8_{label}", fetch)
    assert len(found) == 1 and "did not come" in found[0], found


@pytest.mark.parametrize("fetch, label", [(_FROM_NOW, "now"), (_NO_CURSOR, "own")])
def test_a_poll_that_keeps_every_message_passes(tmp_path: Path, fetch, label) -> None:
    from kazsocial.testing.binding import first_poll_note

    assert _polls(tmp_path, f"kx_r8_{label}", fetch) == []
    assert first_poll_note("sample.network") == ""


def test_without_a_way_to_make_a_message_arrive_the_check_says_so(tmp_path: Path) -> None:
    from kazsocial.testing.binding import first_poll_note

    assert _polls(tmp_path, "kx_r8_silent", _FROM_NOW, hook_=False) == []
    said = first_poll_note("sample.network")
    assert "not proved" in said and "لم يثبت" in said
