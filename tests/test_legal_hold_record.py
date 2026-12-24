"""A legal hold is released, never deleted, and never narrows. In the database."""

from __future__ import annotations

import pytest

from kazsocial.kernel.ids import new_id

import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _hold(ready, classes: str = "'drafts'", subject: str = "null, null") -> str:
    await repair._resume_org(ready, hold=False)
    hold = str(new_id())
    await ready.migrator.execute(
        "insert into legal_holds (id, tenant_id, name, reason, data_classes, subject_kind, "
        f"subject_key_hash) values ('{hold}', '{repair._RESUME_TENANT}', 'h', 'r', "
        f"array[{classes}]::text[], {subject})")
    return hold


def _release(reason: str = "'the case closed'", who: str = "member") -> str:
    member = (
        f"(select id from members where tenant_id = '{repair._RESUME_TENANT}' limit 1)"
        if who == "member" else "null"
    )
    return f"released_at = now(), release_reason = {reason}, released_by = {member}"


async def _refused(ready, statement: str, said: str) -> None:
    with pytest.raises(Exception, match=said):
        await ready.migrator.execute(statement)


async def _row(ready, hold: str) -> str:
    return await ready.migrator.fetch_text(
        "select concat_ws('|', array_to_string(data_classes, ','), subject_kind, "
        "encode(subject_key_hash, 'hex'), (released_at is not null)::text) "
        f"from legal_holds where id = '{hold}'")


def test_a_hold_is_never_deleted(ready) -> None:
    async def body() -> None:
        hold = await _hold(ready)
        await _refused(ready, f"delete from legal_holds where id = '{hold}'", "never deleted")
        await ready.migrator.execute(f"update legal_holds set {_release()} where id = '{hold}'")
        await _refused(ready, f"delete from legal_holds where id = '{hold}'", "never deleted")
        await _refused(ready, "truncate legal_holds cascade", "never deleted")
        assert await _row(ready, hold) == "drafts|true"

    run(body())


def test_a_release_says_who_when_and_why_and_is_not_undone(ready) -> None:
    async def body() -> None:
        hold = await _hold(ready)
        update = "update legal_holds set {} where id = '" + hold + "'"
        for change, said in (
            ("released_at = now()", "who and why"),
            (_release(reason="'  '"), "who and why"),
            (_release(who="nobody"), "who and why"),
            ("release_reason = 'early'", "says when"),
        ):
            await _refused(ready, update.format(change), said)
        assert await _row(ready, hold) == "drafts|false"
        await ready.migrator.execute(update.format(_release()))
        for change in (
            "released_at = null, release_reason = null, released_by = null",
            "released_at = now() + interval '1 day'",
            "release_reason = 'another'",
            "released_by = null",
        ):
            await _refused(ready, update.format(change), "not changed or undone|says when")

    run(body())


def test_a_hold_never_comes_to_cover_less(ready) -> None:
    subject = "'audience_person', '\\x01'::bytea"

    async def body() -> None:
        hold = await _hold(ready, "'drafts', 'private_messages'", subject)
        update = "update legal_holds set {} where id = '" + hold + "'"
        for change in (
            "data_classes = array['drafts']",
            "data_classes = '{}'",
            "data_classes = array['drafts', 'chat_messages']",
            "subject_kind = null, subject_key_hash = null",
            "subject_key_hash = '\\x02'::bytea",
            "subject_kind = 'member'",
        ):
            await _refused(ready, update.format(change), "cover less")
        await ready.migrator.execute(update.format(
            "data_classes = array['private_messages', 'drafts', 'chat_messages']"))
        everything = await _hold(ready, "")
        update = "update legal_holds set {} where id = '" + everything + "'"
        for change in ("data_classes = array['drafts']", f"(subject_kind, subject_key_hash) = ({subject})"):
            await _refused(ready, update.format(change), "cover less")
        assert await _row(ready, everything) == "|false"

    run(body())


def test_removing_the_member_who_released_clears_only_the_name(ready) -> None:
    async def body() -> None:
        hold = await _hold(ready)
        user, member = new_id(), new_id()
        for statement in (
            "insert into users (id, email, email_folded, display_name) values "
            f"('{user}', '{user}@madeup.test', '{user}@madeup.test', 'kim')",
            "insert into members (id, tenant_id, user_id, status, display_name) values "
            f"('{member}', '{repair._RESUME_TENANT}', '{user}', 'active', 'kim')",
            "update legal_holds set released_at = now(), release_reason = 'closed', "
            f"released_by = '{member}' where id = '{hold}'",
            f"delete from members where id = '{member}'",
        ):
            await ready.migrator.execute(statement)
        assert await ready.migrator.fetch_text(
            "select concat_ws('|', (released_by is null)::text, release_reason) "
            f"from legal_holds where id = '{hold}'") == "true|closed"

    run(body())
