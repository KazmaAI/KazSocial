"""Round 8, the inlet (docs/progress-round8-inlet.md).

A report that names no account, the deletion proof's first
insert, and the module check's first poll. Every platform here is made up.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from test_round7_check import _SEED, _database, _fresh, _prove, _table
from test_round7_inlet import _items, _org, _texts
import test_gap_webhook as hook
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

ROOT = Path(__file__).resolve().parents[1]


# -- 1: whose is an unnamed report --------------------------------------------


async def _pair(ready, label: str):
    """One organisation, two accounts, one address."""
    world = await _org(ready, f"{label}-a", f"{label}-b")
    key = await hook._address(world, f"{label}-a", f"{label}-b")

    async def post(*items: dict):
        return await hook._post(world, key, _items(*items), "app-secret")

    return world, post


@pytest.mark.parametrize("text, status", [("banana", 200), ("stop", 503)],
                         ids=["ordinary", "stop"])
def test_an_unreadable_secret_and_an_unnamed_report(ready, text, status) -> None:  # noqa: F811
    async def body() -> None:
        world, post = await _pair(ready, f"r8-unread-{status}")
        await ready.migrator.execute(
            f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
            f"where id = '{world.accounts[f'r8-unread-{status}-b'].id}'")
        # Only a request to stop could a later delivery still apply.
        reply = await post({"account": "", "id": "m1", "text": text})
        assert (reply.status, reply.taken, reply.dropped) == (status, 0, 1)
        assert await _texts(ready, world) == ""
        assert await ready.migrator.fetch_text(
            "select coalesce(string_agg(array_to_string(tags, '+'), ','), '') from conv_people "
            f"where tenant_id = '{world.ctx.tenant_id}'"
        ) == ("never_reply" if text == "stop" else "")

    run(body())


def test_a_dropped_report_is_counted_beside_one_that_reached_both(ready) -> None:  # noqa: F811
    async def body() -> None:
        _world, post = await _pair(ready, "r8-count")
        reply = await post(
            {"account": "", "id": "d1", "kind": "made.gone", "person": "p1", "text": ""},
            {"account": "", "id": "m1"},
        )
        assert (reply.status, reply.taken, reply.dropped) == (200, 2, 1)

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
