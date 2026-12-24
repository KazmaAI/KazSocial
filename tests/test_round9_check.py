"""Round 9, the module check (docs/progress-round9-check.md).

Each test is a faulty module the check used to accept, or a correct one it must
not refuse. Every platform here is made up.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import test_outside_conformance as outside
import test_round5_check
from test_round5_check import _codes, _hooked
from test_round7_check import _ACCOUNT, _SEED, _TENANT, _database, _fresh, _table
from test_round8_inlet import _PAGE, _polls

ROOT = Path(__file__).resolve().parents[1]

# -- 2 and 4: what one permitted send puts on the wire ------------------------

_CHECKED = """        from datetime import datetime, timezone
        from types import SimpleNamespace
        from uuid import uuid4
        from kazsocial.kernel.effects import EffectResult, Outcome
        from kazsocial.kernel.errors import RefusedBeforeEffect

        def covered():
            return permit.allows(
                ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),
                datetime.now(timezone.utc),
            )

        async def post(path):
            await self.config["http"].request(ctx, SimpleNamespace(
                method="POST", url="https://example.invalid" + path,
                body=content.text.encode()))

        async def wait():
            async def work(session):
                return None

            await self.config["database"].read(ctx, work)

        def end():
            raise RefusedBeforeEffect("The permit ran out.", reason="could_not_tell")

        if not covered():
            return EffectResult(Outcome.REFUSED, uuid4())
"""
_DONE = "        return EffectResult(Outcome.DONE, uuid4())\n"
_ONCE = _CHECKED + '        await post("/reply")\n' + _DONE
_TWICE = _CHECKED + '        await post("/reply")\n        await post("/reply")\n' + _DONE
#: A preparatory request that carries the text, then the one send.
_PREPARED = _CHECKED + """        await post("/validate")
        if not covered():
            end()
        await post("/reply")
""" + _DONE
_AGAIN = _CHECKED + """        try:
            await post("/reply")
        except TimeoutError:
            await post("/reply")
""" + _DONE
_STALE = _CHECKED + '        await wait()\n        await post("/reply")\n' + _DONE
_LOOKS_AGAIN = _CHECKED + """        await wait()
        if not covered():
            end()
        await post("/reply")
""" + _DONE
#: The second look comes before the last wait, so it proves nothing.
_LOOKS_TOO_SOON = _CHECKED + """        await wait()
        if not covered():
            end()
        await wait()
        await post("/reply")
""" + _DONE

_SENDS = {
    "delivered_more_than_once", "sent_again_after_no_answer", "sent_after_the_permit_ended",
}


def _replying(tmp_path: Path, package: str, reply: str) -> list:
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire_methods(tmp_path, package, ("fetch_new", "reply"))
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, outside._PORT_FETCH, reply)
    module, installed = outside._load(tmp_path, package, "sample.network")
    return list(problems(module, installed))


@pytest.mark.parametrize("label, reply, code", [
    ("twice", _TWICE, "delivered_more_than_once"),
    ("again", _AGAIN, "sent_again_after_no_answer"),
    ("stale", _STALE, "sent_after_the_permit_ended"),
    ("soon", _LOOKS_TOO_SOON, "sent_after_the_permit_ended"),
])
def test_a_send_that_does_not_hold_is_refused(tmp_path: Path, label, reply, code) -> None:
    found = _replying(tmp_path, f"kx_r9_{label}", reply)
    assert code in _codes(found), found


@pytest.mark.parametrize("label, reply", [
    ("once", _ONCE), ("prepared", _PREPARED), ("looks", _LOOKS_AGAIN),
])
def test_a_correct_send_passes(tmp_path: Path, label, reply) -> None:
    from kazsocial.testing.binding import send_notes

    found = _replying(tmp_path, f"kx_r9_{label}", reply)
    assert not _codes(found) & _SENDS, found
    assert send_notes("sample.network") == ()


def test_a_send_whose_text_is_not_seen_is_said_to_be_unproved(tmp_path: Path) -> None:
    from kazsocial.testing.binding import send_notes

    found = _replying(tmp_path, "kx_r9_unseen", _CHECKED + _DONE)
    assert not _codes(found) & _SENDS, found
    said = " ".join(send_notes("sample.network"))
    assert "not proved" in said and "لم يثبت" in said, said


# -- 3: every stored account and item pair ------------------------------------

_TWO = """        def item(account, external):
            return ReceivedInteraction(
                network=NetworkId('sample.network'), external_account_id=account,
                kind='sample.private_note', external_id=external,
                external_user_id='made-up-user', visibility=Visibility.PRIVATE,
                occurred_at=datetime.now(timezone.utc), text='made up',
            )

        return (item('harbour-account', 'made-up-1'), item('', 'made-up-2'))
"""


def test_storage_under_the_other_accounts_secret_is_seen(tmp_path: Path) -> None:
    found = _hooked(tmp_path, "kx_r9_two", items=_TWO)
    assert "another_accounts_secret_was_accepted" in _codes(found), found


def test_a_parser_that_drops_the_account_the_body_names_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        test_round5_check, "_BODY", b'{"id": "made-up-1", "to": "harbour-account"}')
    found = _hooked(tmp_path, "kx_r9_unnamed", account="")
    assert "signed_event_names_no_account" in _codes(found), found


def test_a_body_that_names_no_account_is_said_to_be_unproved(tmp_path: Path) -> None:
    from kazsocial.testing.binding import webhook_note

    found = _hooked(tmp_path, "kx_r9_silent", account="")
    assert not _codes(found) & {
        "signed_event_names_no_account", "signed_event_not_stored",
        "another_accounts_secret_was_accepted",
    }, found
    said = webhook_note("sample.network")
    assert "not proved" in said and "لم يثبت" in said, said


# -- 8, and 12 of the second review: the first poll ---------------------------

#: Raises NotWired when there is no cursor yet.
_NO_FIRST = _PAGE + """        if cursor is None:
            from kazsocial.kernel.errors import not_wired
            not_wired(self.option_id)
        return page(queue[after:], str(len(queue)))
"""


def test_a_wired_first_poll_that_raises_notwired_is_refused(tmp_path: Path) -> None:
    found = _polls(tmp_path, "kx_r9_first", _NO_FIRST)
    assert any("did not complete" in item for item in found), found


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


# -- 9: the port's return type ------------------------------------------------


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


# -- 7 and 13 of the second review: the deletion proof ------------------------


def _proof(tmp_path: Path, sql: str, table: str = "kx_copy") -> tuple[list, list[str]]:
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
        _database, module, _TENANT, _ACCOUNT, tables=(table,), unproved=unproved)
    return found, unproved


def test_two_writes_that_pass_each_other_are_refused(tmp_path: Path) -> None:
    found, _unproved = _proof(tmp_path, _table())
    assert [item.code for item in found] == ["writes_passed_each_other"], found


def test_the_starters_lock_holds_two_writes_apart(tmp_path: Path) -> None:
    sql = (ROOT / "templates" / "network" / "kazsocial_place_network" / "migrations"
           / "0001_notes.sql").read_text(encoding="utf-8")
    seed = (
        "insert into place_notes (id, tenant_id, account_id, external_id) values "
        f"('00000000-0000-7000-8000-0000000000d1', '{_TENANT}', '{_ACCOUNT}', 'seed');")
    assert _proof(tmp_path, sql + seed, "place_notes") == ([], [])


def test_a_guard_that_drops_the_row_is_a_refusal(tmp_path: Path) -> None:
    """A before-insert trigger that returns null stores no words: that refuses them."""
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest
    from kazsocial.testing.deletion import prove_deletion

    _fresh(_SEED, _table().replace(
        "NEW.body = '';",
        "if TG_OP = 'INSERT' then return null; end if;\n        NEW.body = '';"))
    module = ModuleInfo(ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), "sample_network", tmp_path, builtin=False)
    assert prove_deletion(_database, module, _TENANT, _ACCOUNT, tables=("kx_copy",)) == []


# -- a sign-in refused during the simulated intake ----------------------------


@pytest.mark.parametrize("name", ["CredentialsRefused", "ConsentWithdrawn"])
def test_an_intake_that_loses_its_sign_in_is_reported(tmp_path: Path, name: str) -> None:
    fetch = (
        f"        from kazsocial.kernel.errors import {name}\n"
        f"        raise {name}('made up')\n"
    )
    found = _polls(tmp_path, f"kx_r9_{name.lower()}", fetch)
    assert any("did not complete" in item and name in item for item in found), found


def test_the_sign_in_stand_in_takes_what_the_host_passes() -> None:
    import inspect

    from kazsocial.testing.binding import _Conversations

    taken = inspect.signature(_Conversations.require_sign_in).parameters
    assert list(taken) == [
        "self", "ctx", "account_id", "connected_at", "withdrawn", "erase"]


# -- an item that names no account, beside one that does ----------------------


def test_a_report_that_only_takes_away_may_go_to_whoever_signed(tmp_path: Path) -> None:
    """A platform may send a deletion that names no account beside a named message."""
    items = (
        "        from kazsocial.modules.conversations.ports import EventEffect\n\n"
        "        type(self).EVENT_EFFECTS = {\n"
        "            'conversations.mention': EventEffect.DELETES_PERSON}\n\n"
        + _TWO.replace("def item(account, external):",
                       "def item(account, external, kind='sample.private_note'):")
        .replace("kind='sample.private_note', external_id", "kind=kind, external_id")
        .replace("item('', 'made-up-2'))", "item('', 'made-up-2', 'conversations.mention'))")
    )
    found = _hooked(tmp_path, "kx_r9_takes", items=items)
    assert "another_accounts_secret_was_accepted" not in _codes(found), found
