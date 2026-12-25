"""The staff's inbox: rights, the later writer, what was taken away. Fakes only.

Every name and text here is made up.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, NotWired, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.jobs import JobRun
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.conversations.jobs import JOBS
from kazsocial.modules.conversations.ports import DraftState, DraftVersion, InboxFilter
from kazsocial.modules.conversations.services.drafts import DraftService
from kazsocial.modules.conversations.services.exchange import gone
from kazsocial.modules.conversations.services.inbox import InboxService
from kazsocial.modules.conversations.services.private import ThreadService
from test_start import run

TENANT, MEMBER, ACCOUNT = uuid4(), uuid4(), uuid4()
CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")
NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)


class Database:
    """Answers by a piece of the statement, and keeps what was run.

    ``rights`` is what the member holds on the account.
    """

    def __init__(self, rights=(), rows=None) -> None:
        self.rights, self.rows, self.ran = set(rights), rows or {}, []

    async def transaction(self, ctx, work):
        return await work(self)

    def _find(self, sql, default):
        for key, value in self.rows.items():
            if key in sql:
                return value
        return default

    async def fetch_one(self, sql, params=()):
        self.ran.append((sql, params))
        if "as p0" in sql:
            asked = [params[i] for i in range(1, len(params) - 2, 2)]
            held = {f"p{i}": name in self.rights for i, name in enumerate(asked)}
            return {"workspace_id": None, **held}
        return self._find(sql, None)

    async def fetch_all(self, sql, params=()):
        self.ran.append((sql, params))
        return self._find(sql, [])

    async def fetch_value(self, sql, params=()):
        self.ran.append((sql, params))
        return self._find(sql, None)

    async def execute(self, sql, params=()):
        self.ran.append((sql, params))
        return 1

    def said(self, piece: str) -> list:
        return [params for sql, params in self.ran if piece in sql]


def item_row(**changes):
    row = {
        "id": uuid4(), "account_id": ACCOUNT, "interaction_id": uuid4(), "status": "open",
        "received_at": NOW, "assignee_id": None, "snoozed_until": None, "labels": [],
        "priority": 0, "updated_at": NOW, "escalation_reason": "", "visibility": "public",
    }
    return {**row, **changes}


def test_a_later_member_does_not_overwrite_an_earlier_one() -> None:
    database = Database({"mention.view", "mention.manage"}, rows={"for update of n": item_row()})
    service = InboxService(None, database)
    with pytest.raises(RefusedBeforeEffect):
        run(service.label(CTX, uuid4(), ("made up",), NOW - timedelta(seconds=1)))
    assert not database.said("update conv_inbox_items")


def test_a_private_item_needs_its_own_right() -> None:
    row = item_row(visibility="private")
    database = Database({"mention.view", "mention.manage"}, rows={"from conv_inbox_items n": row})
    with pytest.raises(Exception) as caught:
        run(InboxService(None, database).item(CTX, row["id"]))
    assert not isinstance(caught.value, NotWired)
    assert not database.said("from conv_interactions where")


def test_reading_a_private_item_writes_an_audit_line_without_words() -> None:
    row = item_row(visibility="private")
    database = Database({"mention.view", "dm.view"}, rows={
        "from conv_inbox_items n": row,
        "select account_id, conversation_id": {"account_id": ACCOUNT, "conversation_id": None},
    })
    run(InboxService(None, database).item(CTX, row["id"]))
    lines = database.said("kazsocial_audit_append")
    assert lines and "private.read" in lines[0] and "{}" in lines[0]


def test_a_viewer_cannot_change_an_item() -> None:
    database = Database({"mention.view"}, rows={"for update of n": item_row()})
    with pytest.raises(NotPermitted):
        run(InboxService(None, database).escalate(CTX, uuid4(), "made up", NOW))


def test_the_list_asks_the_private_right_of_every_row() -> None:
    database = Database()
    run(InboxService(None, database).items(CTX, uuid4(), InboxFilter(), PageRequest()))
    sql, params = database.ran[0]
    assert "i.visibility = 'public' or kazsocial_member_may" in sql
    assert "dm.view" in params and "mention.view" in params


def test_words_that_were_taken_are_never_shown_as_empty() -> None:
    base = {
        "text": "", "visibility": "private", "deleted_on_network_at": None,
        "source_erased_at": None, "text_expires_at": None,
    }
    assert gone(base) == "removed"
    assert gone({**base, "source_erased_at": NOW}) == "erased"
    assert gone({**base, "deleted_on_network_at": NOW}) == "deleted_on_network"
    assert gone({**base, "text_expires_at": NOW - timedelta(days=9999)}) == "expired"
    assert gone({**base, "text": "made up"}) == ""


def test_answering_without_a_send_path_writes_nothing() -> None:
    database = Database({"mention.view"})
    with pytest.raises(NotWired):
        run(InboxService(None, database).answer(CTX, uuid4(), "made up", "en", NOW))
    assert database.ran == []


def test_a_member_cannot_mark_a_draft_approved() -> None:
    database = Database({"draft.view", "draft.edit"})
    with pytest.raises(PolicyRefused):
        run(DraftService(None, database=database).set_state(CTX, uuid4(), DraftState.APPROVED))
    assert not database.said("update conv_drafts")


def test_an_edit_of_an_old_version_is_refused() -> None:
    draft = {
        "id": uuid4(), "account_id": ACCOUNT, "state": "drafting", "current_version": 3,
        "source_erased_at": None, "private": False,
    }
    database = Database({"draft.view", "draft.edit"}, rows={"for update of d": draft})
    version = DraftVersion(uuid4(), draft["id"], 3, "made up", "en", NOW)
    with pytest.raises(RefusedBeforeEffect):
        run(DraftService(None, database=database).edit(CTX, version))
    assert not database.said("insert into conv_draft_versions")


def test_private_conversations_need_the_private_right() -> None:
    database = Database({"mention.view"}, rows={"from conv_threads": {"account_id": ACCOUNT}})
    with pytest.raises(Exception) as caught:
        run(ThreadService(None, database).read(CTX, uuid4(), PageRequest()))
    assert not isinstance(caught.value, NotWired)
    assert not database.said("from conv_interactions")


def test_the_job_that_brings_items_back_does_nothing_without_its_part() -> None:
    assert [job.name for job in JOBS] == ["conversations.inbox.return"]
    run(JOBS[0].step(CTX, JobRun()))


def listed(**changes):
    """One row of the list's single read, with what it joins."""
    row = item_row(
        network="x", account_handle="made_up_desk", person_name="Made Up Person",
        person_handle="made_up_person", person_deleted=None, assignee_name="",
        words="made up words", deleted_on_network_at=None, source_erased_at=None,
    )
    return {**row, **changes}


def rows_of(*rows, query=InboxFilter()):
    database = Database(rows={"from conv_inbox_items n": list(rows)})
    page = run(InboxService(None, database).items(CTX, uuid4(), query, PageRequest()))
    return database, page.items


def test_each_row_says_who_and_what_in_one_read() -> None:
    database, (row,) = rows_of(listed(assignee_name="Made Up Colleague"))
    assert len(database.ran) == 1
    assert (row.network, row.person_name, row.words) == ("x", "Made Up Person", "made up words")
    assert (row.private, row.taken, row.assignee_name) == (False, "", "Made Up Colleague")


def test_a_private_row_carries_no_words() -> None:
    database, (row,) = rows_of(listed(visibility="private"))
    assert row.private and row.words == ""
    sql = database.ran[0][0]
    assert "case when i.visibility = 'public' and i.deleted_on_network_at is null" in sql
    assert "i.source_erased_at is null then left(i.text" in sql


def test_deleted_or_erased_words_and_a_deleted_name_are_never_listed() -> None:
    _, rows = rows_of(
        listed(deleted_on_network_at=NOW), listed(source_erased_at=NOW), listed(words=""),
        listed(person_deleted=NOW),
    )
    assert [r.taken for r in rows] == ["deleted_on_network", "erased", "removed", ""]
    assert [r.words for r in rows[:3]] == ["", "", ""]
    assert (rows[3].person_name, rows[3].person_handle) == ("", "")


def test_the_list_can_show_only_private_or_only_public() -> None:
    database, _ = rows_of(query=InboxFilter(private=True))
    sql, params = database.ran[0]
    assert "and i.visibility = %s" in sql and "private" in params


def test_the_private_list_names_the_person_in_one_read() -> None:
    row = {
        "id": uuid4(), "account_id": ACCOUNT, "network": "x", "external_id": "made-up",
        "visibility": "private", "status": "open", "started_at": NOW, "last_activity_at": NOW,
        "reply_window_ends_at": None, "read_at": None,
        "person_name": "Made Up Person", "person_handle": "made_up_person",
    }
    database = Database({"dm.view"}, rows={"from conv_threads t": [row]})
    page = run(ThreadService(None, database).list(CTX, ACCOUNT, PageRequest()))
    assert [(r.person_name, r.person_handle) for r in page.items] == [
        ("Made Up Person", "made_up_person")]
    reads = [sql for sql, _ in database.ran if "conv_people" in sql]
    assert len(reads) == 1 and "p.deleted_on_network_at is null" in reads[0]
