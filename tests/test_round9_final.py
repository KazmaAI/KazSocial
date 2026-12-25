"""Round 9, rule 1: one final question before a delivery write leaves.

``kazsocial_send_stopped`` is one statement, so what it reads held at one
moment. Each change here is committed while the adapter prepares, after every
check the hand-off made. The note of a platform (rule 2) is the other
builder's: these need its ``kazsocial_platform_noted``.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
from datetime import datetime, timezone
from uuid import uuid4

import pytest

import test_gap_templates as templates
import test_private_approval as private
import test_round5_send as settings
import test_round7_send as expiry
from kazsocial.kernel import callguard
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import DraftVersion
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_STATEMENTS = ("execute", "fetch_value", "fetch_one", "fetch_all")
#: Set around ``departure.ask()``. A task the ask starts copies it. Another task does not.
_ASKING: contextvars.ContextVar[list | None] = contextvars.ContextVar(
    "kazsocial_last_question", default=None)


def _departs(world, change=None, asked=None, monkeypatch=None, beside=None) -> list:
    """The adapter prepares, *change* commits, and then its write is about to leave."""
    left: list = []

    async def send(*_args):
        if change is not None:
            await change(world)
        if beside is not None:
            await beside(world)
        departure = callguard.current().departs(
            "POST", "https://example.invalid/send", {}, b"made up")
        token = None
        if asked is not None:
            _note(monkeypatch, asked)
            token = _ASKING.set(asked)
        try:
            await departure.ask()
        finally:
            if token is not None:
                _ASKING.reset(token)
                monkeypatch.undo()
        departure.answered(200)
        left.append(departure)
        return EffectResult(Outcome.DONE, uuid4())

    world.sender.reply = world.sender.send_private = send
    return left


def _note(monkeypatch, asked: list) -> None:
    """Statements from the task that is asking, and from a task that ask starts."""
    real = PostgresDatabase.transaction

    class Noting:
        def __init__(self, session) -> None:
            self._session = session

        def __getattr__(self, name):
            found = getattr(self._session, name)
            if name not in _STATEMENTS:
                return found

            async def noted(sql, *args, **kwargs):
                bucket = _ASKING.get()
                if bucket is asked:
                    bucket.append(sql)
                return await found(sql, *args, **kwargs)

            return noted

    async def transaction(self, ctx, work, *args, **kwargs):
        async def watched(session):
            return await work(Noting(session))

        return await real(self, ctx, watched, *args, **kwargs)

    monkeypatch.setattr(PostgresDatabase, "transaction", transaction)


def _set(sql: str):
    async def change(world) -> None:
        await world.ready.migrator.execute(sql.format(
            tenant=world.ctx.tenant_id, account=world.account_id))

    return change


_DISCONNECTED = _set("update conv_accounts set status = 'disconnected' where id = '{account}'")
_PAUSED = _set("update flows set status = 'paused' where tenant_id = '{tenant}'")
_REMOVED = _set(
    "update members set status = 'suspended' where id in ("
    "select decided_by from approval_decisions where tenant_id = '{tenant}')")
_RETIRED = _set(
    "update conv_message_templates set retired_at = now() where tenant_id = '{tenant}'")


def _window(ends: str):
    async def change(world) -> None:
        await _set(
            "update conv_accounts set reply_window = 'timed' where id = '{account}'")(world)
        await _set(
            "update conv_threads set reply_window_ends_at = now() + interval "
            f"'{ends}' where tenant_id = '{{tenant}}'")(world)

    return change


async def _expired(world) -> None:
    await expiry._expires(world, "-1 second")


async def _other_words(world) -> None:
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=world.draft_id, number=2, text="Other words.",
        language="en", written_at=datetime.now(timezone.utc), by_agent=True))


async def _sent(ready, kind: str, change=None, **watched) -> list:  # noqa: F811
    """One send of *kind*, from the first call to the adapter's write."""
    label = f"r9-final-{kind[:6]}-{uuid4().hex[:6]}"
    if kind == "template":
        world = await templates._closed(ready, label)
        await private._set(world, "none")
        template = await world.store.record_template(world.ctx, templates._record(world))
        draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
        left = _departs(world, change, **watched)
        with contextlib.suppress(Exception):
            await templates._send(world, draft_id)
        return left
    is_private = kind.endswith("private") or kind == "window"
    if kind.startswith("approved"):
        world = await private._asking_world(
            ready, "private-reply" if is_private else "public-reply", label)
        left = _departs(world, change, **watched)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        with contextlib.suppress(Exception):
            await private._approve_and_resume(world)
        return left
    world = await private._sending_world(ready, is_private, label)
    if kind == "admitted":
        # Closed to everyone but this person, before the send begins.
        await _set(
            "insert into governor_circuits (id, tenant_id, account_id, use, mode, "
            "members_allowed, allowed_person_ids) values (gen_random_uuid(), '{tenant}', "
            f"'{{account}}', 'mention', 'closed', false, "
            f"array['{world.interaction.person_id}']::uuid[])")(world)
    if kind == "window":
        await _window("1 hour")(world)
    left = _departs(world, change, **watched)
    with contextlib.suppress(Exception):
        if kind.startswith("automatic"):
            await private.repair._route_automatic(
                world, "flows.send_private" if is_private else "flows.answer")
        elif is_private:
            await private._send(world)
        else:
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
    return left


@pytest.mark.parametrize("kind", [
    "public", "private", "window", "template", "automatic-public", "automatic-private",
    "approved-public", "approved-private", "admitted",
])
def test_a_correct_send_leaves(ready, kind) -> None:  # noqa: F811
    async def body() -> None:
        assert len(await _sent(ready, kind)) == 1

    run(body())


@pytest.mark.parametrize("kind, change", [
    ("public", _DISCONNECTED),
    ("public", _other_words),
    ("window", _window("-1 second")),
    ("template", _RETIRED),
    ("automatic-public", _PAUSED),
    ("approved-public", _expired),
    ("approved-public", _REMOVED),
    ("approved-private", _DISCONNECTED),
], ids=[
    "disconnected", "new-words", "window-passed", "template-retired", "flow-paused",
    "approval-expired", "approver-suspended", "approved-private-disconnected",
])
def test_what_ended_while_the_adapter_prepared_does_not_leave(ready, kind, change) -> None:  # noqa: F811
    async def body() -> None:
        assert await _sent(ready, kind, change) == []

    run(body())


def test_the_last_question_is_one_statement(ready, monkeypatch) -> None:  # noqa: F811
    """``departure.ask`` sends one statement. A statement from another task is not it."""

    async def body() -> None:
        asked: list = []
        assert len(await _sent(
            ready, "approved-public", asked=asked, monkeypatch=monkeypatch)) == 1
        assert len(asked) == 1 and "kazsocial_send_stopped" in asked[0], asked

    run(body())


def test_a_second_statement_on_the_asking_path_still_fails(ready, monkeypatch) -> None:  # noqa: F811
    """A statement the asking task adds is counted, so the same assertion fails."""
    from kazsocial.modules.flows.adapters import flow_sql
    from kazsocial.modules.flows.services.loop import FlowService

    real = FlowService._send_stopped

    async def two(self, ctx, record, decision_id, no_window, settings):
        found = await real(self, ctx, record, decision_id, no_window, settings)
        if _ASKING.get() is not None:
            database = flow_sql._db(self._store)

            async def work(session):
                await session.execute("select 1")

            await database.transaction(ctx, work)
        return found

    monkeypatch.setattr(FlowService, "_send_stopped", two)

    async def body() -> None:
        asked: list = []
        assert len(await _sent(
            ready, "approved-public", asked=asked, monkeypatch=monkeypatch)) == 1
        assert len(asked) == 1 and "kazsocial_send_stopped" in asked[0], asked

    with pytest.raises(AssertionError, match="select 1"):
        run(body())


def test_a_statement_from_another_task_is_not_counted(ready, monkeypatch) -> None:  # noqa: F811
    """A statement a task already running sends during the question is not counted."""
    from kazsocial.modules.flows.services.loop import FlowService

    real = FlowService._send_stopped
    gate = asyncio.Event()
    went = asyncio.Event()

    async def beside(world) -> None:
        database = world.ready.app

        async def other() -> None:
            await gate.wait()

            async def work(session):
                await session.execute("select 1")
                went.set()

            await database.transaction(world.ctx, work)

        asyncio.create_task(other())

    async def wrapped(self, ctx, record, decision_id, no_window, settings):
        if _ASKING.get() is not None:
            gate.set()
            await asyncio.wait_for(went.wait(), 10)
        return await real(self, ctx, record, decision_id, no_window, settings)

    monkeypatch.setattr(FlowService, "_send_stopped", wrapped)

    async def body() -> None:
        asked: list = []
        assert len(await _sent(
            ready, "approved-public", asked=asked, monkeypatch=monkeypatch,
            beside=beside)) == 1
        assert len(asked) == 1 and "kazsocial_send_stopped" in asked[0], asked

    run(body())


async def _crisis(world) -> None:
    await _set(
        "insert into crisis_modes (id, tenant_id, workspace_id, level) values "
        f"(gen_random_uuid(), '{{tenant}}', '{world.workspace}', 'active') "
        "on conflict (tenant_id, workspace_id) do update set level = 'active'")(world)


@pytest.mark.parametrize("kind", ["public", "private", "approved-public"])
@pytest.mark.parametrize("change", [
    _crisis, settings._circuit_closed, settings._circuit_default_closed,
    private.repair._v_option_off,
], ids=["crisis", "circuit-closed", "default-closed", "option-off"])
def test_a_setting_that_stops_sending_holds_what_is_about_to_leave(
    ready, change, kind,  # noqa: F811
) -> None:
    async def body() -> None:
        assert await _sent(ready, kind, change) == []

    run(body())


def test_a_platforms_note_has_words_of_its_own() -> None:
    from kazsocial.modules.flows.services import loop

    words = loop._REVOKED["noted"]
    assert "consent was withdrawn" in words and "سُحبت" in words
