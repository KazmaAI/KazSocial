"""A person's words do not outlive the person, the content, the expiry or an opt-out.

The review's failure: a private message was answered by a draft that quoted
it, and after the person was deleted the draft and the approval card kept the
quote. The first test holds the declared decision for every text column in
tests/text_columns.toml; the others run the erasure against a waiting reply.
"""

from __future__ import annotations

import tomllib
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.registry import table_owners
from kazsocial.modules.conversations.ports import DraftVersion

import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (ready is the fixture)

TABLE = Path(__file__).with_name("text_columns.toml")
_TEXT_TYPES = ("text", "ARRAY", "jsonb", "json", "bytea", "character varying", "character",
               "USER-DEFINED")
_QUOTE = "You wrote: my made-up secret. Here is the answer."


def _declared() -> tuple[dict, set[str]]:
    data = tomllib.loads(TABLE.read_text(encoding="utf-8"))
    other = {
        f"{table}.{item.split('=')[0]}"
        for table, items in data["other"].items() for item in items.split()
    }
    return data["words"], other


def test_every_words_column_names_all_four_clearings() -> None:
    words, other = _declared()
    assert not set(words) & other
    for column, rules in words.items():
        assert set(rules) == {"content", "person", "expiry", "opt_out"}, column
        for rule in rules.values():
            assert rule.split(":")[0] in {"cleared", "removed", "kept", "gap"}, column


def test_every_text_column_has_a_declared_decision(ready: SimpleNamespace) -> None:
    run(_columns(ready))


async def _columns(ready: SimpleNamespace) -> None:
    types = ", ".join(f"'{name}'" for name in _TEXT_TYPES)
    found = await ready.migrator.fetch_text(
        "select string_agg(c.table_name || '.' || c.column_name, ' ') "
        "from information_schema.columns c join information_schema.tables t "
        "on t.table_schema = c.table_schema and t.table_name = c.table_name "
        "and t.table_type = 'BASE TABLE' "
        f"where c.table_schema = 'public' and c.data_type in ({types})"
    )
    owned = set(table_owners(find_builtin()))
    columns = {name for name in found.split() if name.split(".")[0] in owned}
    words, other = _declared()
    declared = set(words) | other
    assert sorted(columns - declared) == [], "a new text column needs a decision"
    assert sorted(declared - columns) == [], "a declared column no longer exists"


# -- the waiting reply -------------------------------------------------------


async def _case(ready, *, private: bool = False):
    """A reply waiting for approval, with a delivered card that quotes the person."""
    world = await repair._resume_org(ready, hold=False)
    case = await repair._waiting_reply(ready, world, "erase", _QUOTE)
    if private:
        await ready.migrator.execute(
            "update conv_interactions set visibility = 'private', "
            "text = 'my made-up secret', text_expires_at = now() + interval '1 day' "
            f"where id = '{case['interaction']}'"
        )
    await ready.migrator.execute(
        "insert into channel_messages (id, tenant_id, connection_id, direction, "
        "external_chat_id, member_id, kind, body, approval_request_id) values "
        f"('{new_id()}', '{repair._RESUME_TENANT}', '{world.connection}', 'outbound', 'chat', "
        f"'{world.member}', 'card', '{_QUOTE}', '{case['request']}')"
    )
    return world, case


async def _state(ready, case) -> dict[str, str]:
    value = ready.migrator.fetch_text
    return {
        "draft": await value(
            f"select text from conv_draft_versions where draft_id = '{case['draft']}'"),
        "card": await value(
            "select coalesce(body, '') from channel_messages "
            f"where approval_request_id = '{case['request']}'"),
        "state": await value(f"select state from conv_drafts where id = '{case['draft']}'"),
        "request": await repair._request_state(ready, case["request"]),
        "digest": await value(
            f"select subject_digest from approval_requests where id = '{case['request']}'"),
    }


async def _tombstone(ready, subject: str, external: str) -> None:
    account = await ready.migrator.fetch_text(
        "select id::text from conv_accounts "
        f"where tenant_id = '{repair._RESUME_TENANT}' "
        f"and external_id = 'acct-erase-{repair._RESUME_TENANT[-12:]}'")
    await ready.migrator.execute(
        "insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject, "
        f"kind, network_at) values ('{new_id()}', '{repair._RESUME_TENANT}', '{account}', "
        f"'{external}', '{subject}', 'deleted', now())")


async def _press_and_run(world, case) -> None:
    world.channel.press(f"approve:{case['card']}")
    await world.desk.receive(world.ctx, {}, b"{}")
    await repair._work(world.ctx, world.host, world.flows)


def _assert_erased(state: dict[str, str]) -> None:
    assert state["draft"] == ""
    assert state["card"] == ""
    assert state["state"] == "discarded"
    assert state["request"] == "cancelled"
    assert state["digest"], "the digest stays as proof"


async def _assert_refused(ready, world, case) -> None:
    await _press_and_run(world, case)
    assert world.sender.sent == []
    # A network deletion removes the run itself; the other causes end it refused.
    assert await repair._run_state(ready, case["run"]) in ("", "refused")
    # A later write keeps its row without the words.
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=case["draft"], number=2, text=_QUOTE, language="en",
        written_at=datetime.now(timezone.utc), by_agent=True, note=_QUOTE,
    ))
    written = await ready.migrator.fetch_text(
        "select text || note from conv_draft_versions "
        f"where draft_id = '{case['draft']}' and number = 2")
    assert written == ""


@pytest.mark.parametrize("subject", ["person", "content"])
def test_a_network_deletion_erases_the_draft_and_the_card(ready, subject: str) -> None:
    async def body() -> None:
        world, case = await _case(ready)
        await _tombstone(ready, subject, "person-erase" if subject == "person" else "post-erase")
        _assert_erased(await _state(ready, case))
        await _assert_refused(ready, world, case)

    run(body())


@pytest.mark.parametrize("subject", ["person", "content"])
def test_an_escalation_reason_does_not_outlive_the_words(ready, subject: str) -> None:
    async def body() -> None:
        _world, case = await _case(ready)
        item = new_id()
        await ready.migrator.execute(
            "insert into conv_inbox_items (id, tenant_id, account_id, interaction_id, "
            f"status, received_at) select '{item}', tenant_id, account_id, id, 'escalated', "
            f"received_at from conv_interactions where id = '{case['interaction']}'")
        write = (
            f"update conv_inbox_items set escalation_reason = '{_QUOTE}' where id = '{item}'")
        read = f"select escalation_reason from conv_inbox_items where id = '{item}'"
        await ready.migrator.execute(write)
        assert await ready.migrator.fetch_text(read) == _QUOTE
        await _tombstone(ready, subject, "person-erase" if subject == "person" else "post-erase")
        assert await ready.migrator.fetch_text(read) == ""
        # A reason written after the erasure is not kept either.
        await ready.migrator.execute(write)
        assert await ready.migrator.fetch_text(read) == ""

    run(body())


def test_removing_the_person_row_erases_the_draft(ready) -> None:
    async def body() -> None:
        _world, case = await _case(ready)
        await ready.migrator.execute(f"delete from conv_people where id = '{case['person']}'")
        _assert_erased(await _state(ready, case))

    run(body())


def test_an_expired_private_text_erases_what_was_made_from_it(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        # A handled reply already emptied the source. Only its expiry is left.
        await world.store.release_interaction_text(world.ctx, case["interaction"])
        assert await world.store.clear_expired_private_text(world.ctx) == 0
        assert (await _state(ready, case))["draft"] == _QUOTE
        await ready.migrator.execute(
            "update conv_interactions set text_expires_at = now() - interval '1 second' "
            f"where id = '{case['interaction']}'")
        await world.store.clear_expired_private_text(world.ctx)
        _assert_erased(await _state(ready, case))
        await _assert_refused(ready, world, case)

    run(body())


def test_an_opt_out_erases_the_private_words_and_what_was_made_from_them(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        await ready.migrator.execute(
            f"update conv_people set tags = array['never_reply'] where id = '{case['person']}'")
        _assert_erased(await _state(ready, case))
        assert await ready.migrator.fetch_text(
            f"select text from conv_interactions where id = '{case['interaction']}'") == ""
        await _assert_refused(ready, world, case)

    run(body())


def test_a_legal_hold_keeps_the_text_and_still_refuses_the_send(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        hold = new_id()
        await ready.migrator.execute(
            "insert into legal_holds (id, tenant_id, name, reason, data_classes) values "
            f"('{hold}', '{repair._RESUME_TENANT}', 'h', 'r', "
            "array['drafts', 'chat_messages', 'private_messages'])")
        await ready.migrator.execute(
            f"update conv_people set tags = array['never_reply'] where id = '{case['person']}'")
        state = await _state(ready, case)
        assert state["draft"] == _QUOTE and state["card"] == _QUOTE
        assert state["state"] == "discarded" and state["request"] == "cancelled"
        await _press_and_run(world, case)
        assert world.sender.sent == []
        # A network's own deletion is not held.
        await _tombstone(ready, "person", "person-erase")
        _assert_erased(await _state(ready, case))

    run(body())


def test_a_send_that_slips_past_the_checks_is_refused_at_the_publication(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready)
        await ready.migrator.execute(
            "update conv_drafts set source_erased_at = now(), source_erased_cause = 'expired' "
            f"where id = '{case['draft']}'")
        from kazsocial.kernel.errors import RefusedBeforeEffect
        from kazsocial.modules.conversations.ports import Publication, PublicationState

        with pytest.raises(RefusedBeforeEffect):
            await world.store.record_publication(world.ctx, Publication(
                id=new_id(), account_id=case["account"], action="conversations.reply",
                state=PublicationState.PENDING, created_at=datetime.now(timezone.utc),
                draft_id=case["draft"],
            ))
        with pytest.raises(PolicyRefused):
            await world.desk.send_card(
                world.ctx, None, case["request"], None, SimpleNamespace(text=""))

    run(body())


# -- a hold refuses a removal, and a release is followed by the clearing -------


async def _hold(ready, classes: str) -> str:
    hold = str(new_id())
    await ready.migrator.execute(
        "insert into legal_holds (id, tenant_id, name, reason, data_classes) values "
        f"('{hold}', '{repair._RESUME_TENANT}', 'h', 'r', array[{classes}]::text[])")
    return hold


async def _release(ready, hold: str) -> None:
    await ready.migrator.execute(
        "update legal_holds set released_at = now(), release_reason = 'the case closed', "
        "released_by = (select id from members "
        f"where tenant_id = '{repair._RESUME_TENANT}' limit 1) where id = '{hold}'")


@pytest.mark.parametrize("row", ["person", "interaction"])
@pytest.mark.parametrize("classes", ["'drafts'", ""], ids=["one-class", "everything"])
def test_a_hold_refuses_the_removal_of_a_row(ready, row: str, classes: str) -> None:
    async def body() -> None:
        _world, case = await _case(ready, private=True)
        hold = await _hold(ready, classes)
        table = "conv_people" if row == "person" else "conv_interactions"
        for where in (f"id = '{case[row]}'", f"tenant_id = '{repair._RESUME_TENANT}'"):
            with pytest.raises(Exception, match="legal hold is in force"):
                await ready.migrator.execute(f"delete from {table} where {where}")
        state = await _state(ready, case)
        assert state["draft"] == _QUOTE and state["card"] == _QUOTE
        assert state["request"] != "cancelled"
        assert await ready.migrator.fetch_text(
            f"select text from conv_interactions where id = '{case['interaction']}'"
        ) == "my made-up secret"
        await _release(ready, hold)
        await ready.migrator.execute(f"delete from {table} where id = '{case[row]}'")
        _assert_erased(await _state(ready, case))

    run(body())


def test_a_network_deletion_and_a_deletion_wins_rule_still_remove_a_row(ready) -> None:
    async def body() -> None:
        _world, case = await _case(ready)
        await _hold(ready, "")
        await _tombstone(ready, "person", "person-erase")
        _assert_erased(await _state(ready, case))
        await ready.migrator.execute(f"delete from conv_people where id = '{case['person']}'")

        _world, case = await _case(ready)
        await _hold(ready, "'drafts'")
        await ready.migrator.execute(
            "insert into retention_policies (id, tenant_id, data_class, precedence) values "
            f"('{new_id()}', '{repair._RESUME_TENANT}', 'drafts', 'deletion_wins')")
        await ready.migrator.execute(f"delete from conv_people where id = '{case['person']}'")
        _assert_erased(await _state(ready, case))

    run(body())


def test_a_hold_on_an_unrelated_class_refuses_nothing(ready) -> None:
    async def body() -> None:
        _world, case = await _case(ready)
        await _hold(ready, "'members'")
        await ready.migrator.execute(f"delete from conv_people where id = '{case['person']}'")
        _assert_erased(await _state(ready, case))

    run(body())


@pytest.mark.parametrize("drafts", [True, False], ids=["drafts-held", "drafts-not-held"])
def test_the_run_after_a_release_clears_everything_the_hold_kept(ready, drafts: bool) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        value = ready.migrator.fetch_text
        tenant = repair._RESUME_TENANT
        agent_run, step = new_id(), new_id()
        await ready.migrator.execute(
            "insert into draft_comments (id, tenant_id, request_id, author_member_id, body) "
            f"values ('{new_id()}', '{tenant}', '{case['request']}', '{world.member}', "
            f"'{_QUOTE}')")
        await ready.migrator.execute(
            "insert into agent_runs (id, tenant_id, trigger, draft_id) values "
            f"('{agent_run}', '{tenant}', 'test', '{case['draft']}')")
        await ready.migrator.execute(
            "insert into agent_steps (id, tenant_id, run_id, seq, kind, summary) values "
            f"('{step}', '{tenant}', '{agent_run}', 1, 'note', '{_QUOTE}')")
        await ready.migrator.execute(
            "insert into memory_episodes (id, tenant_id, account_id, person_id, kind, "
            "source_kind, source_id, occurred_at, body, speaker_kind, provenance) values "
            f"('{new_id()}', '{tenant}', '{case['account']}', '{case['person']}', 'dm_in', "
            "'interaction', 'post-erase', now(), 'my made-up secret', 'the_person', "
            "'private_message')")
        await ready.migrator.execute(
            "insert into escalations (id, tenant_id, trigger, reason, person_id, "
            f"interaction_id) values ('{new_id()}', '{tenant}', 'complaint', '{_QUOTE}', "
            f"'{case['person']}', '{case['interaction']}')")

        async def left() -> tuple[str, ...]:
            state = await _state(ready, case)
            return (
                state["draft"], state["card"],
                await value(f"select body from draft_comments where request_id = "
                            f"'{case['request']}'"),
                await value(f"select coalesce(summary, '') from agent_steps where id = '{step}'"),
                await value("select count(*) from memory_episodes "
                            f"where person_id = '{case['person']}'"),
                await value(f"select reason from escalations where interaction_id = "
                            f"'{case['interaction']}'"),
            )

        kept = (_QUOTE if drafts else "", _QUOTE, _QUOTE, _QUOTE, "1", _QUOTE)
        gone = ("", "", "", "", "0", "")
        classes = "'chat_messages', 'approvals', 'agent_traces', 'audience_memory'"
        if drafts:
            classes = f"'drafts', {classes}"
        first = await _hold(ready, classes)
        second = await _hold(ready, classes)
        await ready.migrator.execute(
            "update conv_interactions set text_expires_at = now() - interval '1 second' "
            f"where id = '{case['interaction']}'")
        await world.store.clear_expired_private_text(world.ctx)
        assert await left() == kept
        await _release(ready, first)
        await world.store.clear_expired_private_text(world.ctx)
        assert await left() == kept, "the second hold is still in force"
        await _release(ready, second)
        await world.store.clear_expired_private_text(world.ctx)
        assert await left() == gone

    run(body())


def test_the_run_after_a_release_clears_what_an_opt_out_left(ready) -> None:
    async def body() -> None:
        world, case = await _case(ready, private=True)
        value = ready.migrator.fetch_text
        await ready.migrator.execute(
            "insert into memory_episodes (id, tenant_id, account_id, person_id, kind, "
            "source_kind, occurred_at, body, speaker_kind, provenance) values "
            f"('{new_id()}', '{repair._RESUME_TENANT}', '{case['account']}', "
            f"'{case['person']}', 'dm_out', 'interaction', now(), 'our made-up answer', "
            "'the_organisation', 'private_message')")
        hold = await _hold(
            ready, "'drafts', 'chat_messages', 'private_messages', 'audience_memory'")
        await ready.migrator.execute(
            f"update conv_people set tags = array['never_reply'] where id = '{case['person']}'")
        await _release(ready, hold)
        await world.store.clear_expired_private_text(world.ctx)
        _assert_erased(await _state(ready, case))
        assert await value(
            f"select text from conv_interactions where id = '{case['interaction']}'") == ""
        assert await value(
            f"select count(*) from memory_episodes where person_id = '{case['person']}'") == "0"

    run(body())
