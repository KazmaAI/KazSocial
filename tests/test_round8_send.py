"""Round eight: the send path. Findings 2, 3, 4, 6 and 7 of the review of 936b598.

Each test states the failure the review names.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

import test_gap_events as events
import test_gaps_receive as receive
import test_inbound_events as inbound
import test_private_approval as private
import test_round6_people as people
import test_round7_desk as desk
import test_round7_inlet as inlet
import test_round7_send as before
import test_runtime_repair as repair
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ContentGone, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import FloorVerdict, PublicationState
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.governor.ports import UseKind
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.storage.adapters.postgres import sql_statements
from kazsocial.testing.permits import _permit_for_check
from test_private_approval import ready, run  # noqa: F401  (the module fixture)

_MODULES = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"


async def _scalar(world, statement: str) -> str:
    return str(await world.ready.migrator.fetch_text(statement))


async def _repairs(world, migration: str) -> None:
    """Run the data repairs of one migration, as the upgrade does."""
    body = (_MODULES / migration).read_text(encoding="utf-8")
    body = "\n".join(line for line in body.splitlines() if not line.startswith("--"))
    found = [s for s in sql_statements(body) if s.lstrip().lower().startswith("update")]
    assert found, migration
    for statement in found:
        await world.ready.migrator.execute(statement)


# -- 2: a permit ends no later than its approval --------------------------------------


def test_a_slow_answer_does_not_lengthen_the_permit(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r8-slow-answer")
        parts = await repair._matrix_waiting(world)
        await repair._matrix_approve(world, parts.request)
        await before._expires(world, "20 seconds")
        allowed = await world.governor.decide(
            world.ctx, parts.proposed, UseKind.MENTION, requires_approval=True)
        real = world.governor._value

        async def slow(ctx, sql, params=()):
            found = await real(ctx, sql, params)
            if "kazsocial_approval_expires_at" in sql:
                await asyncio.sleep(2)
            return found

        world.governor._value = slow
        permit = await world.governor.permit(world.ctx, allowed.id)
        left = (permit.expires_at - datetime.now(timezone.utc)).total_seconds()
        stored = float(await _scalar(
            world, "select extract(epoch from (expires_at - clock_timestamp())) "
            f"from approval_requests where id = '{parts.request}'"))
        assert left <= stored + 0.5, (left, stored)

    run(scenario())


def _expire_now(permit: Permit) -> None:
    """The permit's end passes while the adapter waits."""
    object.__setattr__(permit, "expires_at", datetime.now(timezone.utc))


def test_line_looks_at_the_permit_again_after_its_token() -> None:
    sim = desk.line.LineSimulator()
    adapter = desk.LineNetwork({**desk.line.check_doubles(), "http": sim})
    calls: list = []
    send = sim.request

    async def seen(*args):
        calls.append(args)
        return await send(*args)

    sim.request = seen
    token = adapter._access_token
    given: list = []
    real = adapter.send_private

    async def send_private(ctx, permit, *args):
        given.append(permit)
        return await real(ctx, permit, *args)

    async def slow(ctx, account_id):
        found = await token(ctx, account_id)
        _expire_now(given[0])
        return found

    adapter.send_private, adapter._access_token = send_private, slow
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(desk._line_send(adapter, TenantId(uuid4())))
    assert refused.value.reason == "could_not_tell" and calls == []


def test_mastodon_looks_at_the_permit_again_before_it_posts() -> None:
    from kazsocial_mastodon_network.adapters.network import MastodonNetwork, post_reply

    posted: list = []
    tenant, account = TenantId(uuid4()), uuid4()
    permit = _permit_for_check(
        tenant, "mastodon.reply", "mastodon.network", str(account), str(uuid4()), "d")

    class Settings:
        async def value(self, ctx, key):
            del ctx
            return {"mastodon.account.bot": "true"}.get(key, "read_18_December_2026")

    class Http:
        async def request(self, ctx, request):
            if request.method == "POST":
                posted.append(request.url)
                return SimpleNamespace(status_code=200, body=b'{"id":"9"}')
            return SimpleNamespace(status_code=200, body=b'{"id":"1","visibility":"public"}')

    adapter = MastodonNetwork({"settings": Settings(), "base_url": "http://127.0.0.1:9",
                               "http": Http()})

    async def allowed(ctx):
        return {}

    async def token(ctx):
        return "made-up"

    async def counted(ctx):
        # The permit ends while the request is counted, after every earlier read.
        counts.append(1)
        if len(counts) == 2:
            _expire_now(permit)
        return True

    counts: list = []
    adapter._recorded, adapter._token, adapter._take_rate = allowed, token, counted
    adapter._client = lambda: adapter._given["http"]
    import kazsocial_mastodon_network.adapters.network as module

    floors, module.floors_allow = module.floors_allow, lambda *args: True
    try:
        with pytest.raises(RefusedBeforeEffect) as refused:
            run(post_reply(adapter, SimpleNamespace(tenant_id=tenant), permit, account, "1",
                           SimpleNamespace(text="made up")))
    finally:
        module.floors_allow = floors
    assert refused.value.reason == "could_not_tell" and posted == []


def test_bluesky_looks_at_the_permit_again_after_counting(monkeypatch) -> None:
    from kazsocial_bluesky_network import limits
    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    tenant, account = TenantId(uuid4()), uuid4()
    permit = _permit_for_check(
        tenant, "conversations.reply", "bluesky.network", str(account), str(uuid4()), "d")
    calls: list = []

    class Http:
        async def request(self, ctx, request):
            calls.append(request)
            raise AssertionError("nothing may leave")

    async def claim(adapter, ctx, account_id, points):
        _expire_now(permit)

    monkeypatch.setattr(limits, "claim", claim)
    adapter = BlueskyNetwork({"http": Http(), "base_url": "http://127.0.0.1:1"})
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(adapter.reply(SimpleNamespace(tenant_id=tenant), permit, account, "1",
                          SimpleNamespace(text="made up", extras={"effect_id": new_id()})))
    assert refused.value.reason == "could_not_tell" and calls == []


# -- 3: an edit while an earlier send is running ---------------------------------------


async def _automatic(world) -> Host:
    await world.flows._store.create_flow(world.ctx, Flow(
        id=FlowId(new_id()), name="answer", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC,
    ))
    return Host(SimpleNamespace(), world.flows._conversations, world.flows)


async def _work(world) -> str:
    return await _scalar(
        world, "select status from conv_intake_work "
        f"where interaction_id = '{world.interaction.id}'")


async def _drain(world, host) -> None:
    await world.ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = null "
        f"where tenant_id = '{world.tenant}' and status = 'pending'")
    await host.drain(world.ctx, world.account_id, budget_s=None)


async def _statuses(world) -> list[str]:
    found = await world.flows._store.runs_for_interaction(world.ctx, world.interaction.id)
    return sorted(item.status.value for item in found)


def _edit_and_hand(world, host, seen: list):
    async def step() -> None:
        await events._edit_in(world, "Other words.")
        await _drain(world, host)
        seen.append(await _work(world))

    return step


def test_an_edit_during_an_attempt_that_is_refused_is_still_answered(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r8-edit-refused")
        host = await _automatic(world)
        seen: list = []
        before._on_record(world, _edit_and_hand(world, host, seen))
        first = await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert first.outcome is Outcome.REFUSED and world.sender.sent == []
        assert seen == ["pending"], "the newer work ended while the earlier send ran"
        await _drain(world, host)
        assert world.sender.sent == ["A drafted reply."]
        assert await _work(world) == "done"

    run(scenario())


def test_an_edit_during_an_attempt_that_lands_gets_no_second_reply(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r8-edit-landed")
        host = await _automatic(world)
        seen: list = []
        reply = world.sender.reply

        async def landing(*args):
            await _edit_and_hand(world, host, seen)()
            return await reply(*args)

        world.sender.reply = landing
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert seen == ["pending"]
        await _drain(world, host)
        assert world.sender.sent == ["First wording."]
        assert await _work(world) == "done" and "done" in await _statuses(world)

    run(scenario())


def test_new_words_wait_for_an_approved_send_of_the_old_ones(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r8-edit-approved")
        host = await _automatic(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        seen: list = []
        before._on_record(world, _edit_and_hand(world, host, seen))
        await private._approve_and_resume(world)
        assert world.sender.sent == []
        assert seen == ["pending"], "the new words were dropped behind the old waiting run"
        await _drain(world, host)
        assert len(world.desk.requests) == 2
        world.label += "-again"
        await repair._matrix_approve(world, world.desk.requests[-1])
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["A drafted reply."]

    run(scenario())


def test_a_send_that_left_before_its_run_was_stored_gets_its_run(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r8-no-run")
        store = world.flows._store
        real = store.start_run

        async def dies(*args, **kwargs):
            store.start_run = real
            raise RuntimeError("the worker stopped")

        store.start_run = dies
        with pytest.raises(RuntimeError):
            await repair._route_automatic(world)
        await repair._route_automatic(world)
        assert world.sender.sent == ["A drafted reply."]
        assert await _statuses(world) == ["done"]

    run(scenario())


# -- 4: an empty publication id is no id -----------------------------------------------


@pytest.mark.parametrize("blank", ["", "  ", "\t\n"])
def test_a_blank_id_is_no_id(blank) -> None:
    assert EffectResult(Outcome.DONE, new_id(), external_id=blank).external_id is None
    assert EffectResult(Outcome.DONE, new_id(), external_id=" 7").external_id == " 7"


@pytest.mark.parametrize("blank", ["", "  "], ids=["empty", "spaces"])
def test_a_stop_is_honoured_after_a_post_with_a_blank_id(ready, blank) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        posted = await events._publication(world, None)
        await world.store.set_publication_state(
            world.ctx, posted, PublicationState.PUBLISHED, blank, "")
        assert (await world.store.get_publication(world.ctx, posted)).external_id is None
        await inbound._deliver(world, people._stop("the-real-parent"))
        assert await events._tags(ready, world) == "never_reply"

    run(body())


def test_a_send_that_answers_a_blank_id_stores_none(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r8-blank-send")

        async def reply(ctx, permit, account_id, target, content):
            return EffectResult(Outcome.DONE, content.extras["effect_id"], external_id=" ")

        world.sender.reply = reply
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        for table in ("effect_journal", "conv_publications"):
            assert await _scalar(
                world, f"select count(*)::text from {table} "
                f"where tenant_id = '{world.tenant}' and external_id is not null") == "0", table

    run(scenario())


def test_the_upgrade_repairs_stored_blank_ids_and_applies_kept_stops(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        world.ready = ready
        posted = await events._publication(world, None)
        await inbound._deliver(world, people._stop("unknown-to-us"))
        assert await people._kept(ready, world) == "1"
        await ready.migrator.execute(
            "alter table conv_publications disable trigger user;"
            "update conv_publications set state = 'published', external_id = '' "
            f"where id = '{posted}';"
            "alter table conv_publications enable trigger user")
        await _repairs(world, "conversations/migrations/0043_blank_ids.sql")
        assert (await world.store.get_publication(world.ctx, posted)).external_id is None
        assert await events._tags(ready, world) == "never_reply"
        assert await people._kept(ready, world) == "0"

    run(body())


# -- 6: a floor's words about a private message are not stored ------------------------


async def _stored_reasons(world) -> str:
    return await _scalar(
        world, "select coalesce(string_agg(coalesce(reason_en, '') || ' ' || "
        "coalesce(reason_ar, ''), chr(10)), '') from governor_decisions "
        f"where tenant_id = '{world.tenant}'")


async def _event_words(world) -> str:
    return await _scalar(
        world, "select coalesce(string_agg(payload::text, chr(10)), '') from domain_events "
        f"where tenant_id = '{world.tenant}' and event_type = 'flows.run_refused'")


def test_a_private_floor_refusal_stores_the_declared_title(ready) -> None:  # noqa: F811
    async def body() -> None:
        async def arrange(world) -> None:
            inlet._floor_quoting(world)

        world = await inlet._refused(ready, "r8-first", is_private=True, arrange=arrange)
        world.ready = ready
        stored = await _stored_reasons(world)
        assert "hello" not in stored and stored, stored
        assert "hello" not in await _event_words(world)

    run(body())


def test_a_floor_that_refuses_after_the_wait_stores_no_private_word(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "private-reply", "r8-waited-floor")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)

        async def quoting(world) -> None:
            inlet._floor_quoting(world)

        await private._approve_and_resume(world, quoting)
        assert world.sender.sent == []
        assert "hello" not in await _stored_reasons(world)
        assert "hello" not in await _event_words(world)

    run(scenario())


def test_a_floor_that_wants_a_person_stores_no_private_word(ready) -> None:  # noqa: F811
    """A floor may ask instead of refuse, and what it says then is stored too."""
    async def scenario() -> None:
        world = await private._asking_world(ready, "private-reply", "r8-asking-floor")
        await private._set(world, "none")

        async def check(ctx, proposed):
            del ctx, proposed
            said = Bilingual("Ask first: hello", "اسأل أولا: hello")
            return tuple(FloorVerdict(floor, False, said, True) for floor in world.sender._floors)

        world.sender.check = check
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []
        stored = await _stored_reasons(world)
        assert stored.strip() and "hello" not in stored, stored

    run(scenario())


async def _public_refusal(ready, label: str):  # noqa: F811
    """A public refusal, with the floor's own words stored as the code of 0030 left them."""
    async def arrange(world) -> None:
        inlet._floor_quoting(world)

    world = await inlet._refused(ready, label, is_private=False, arrange=arrange)
    world.ready = ready
    await world.ready.migrator.execute(
        "update governor_decisions set reason_en = 'Refused: hello', "
        "reason_ar = 'مرفوض: hello' "
        f"where tenant_id = '{world.tenant}' and floor_ids <> '{{}}'")
    await world.ready.migrator.execute(
        "update domain_events set payload = payload || jsonb_build_object("
        "'reason_en', 'Refused: hello', 'reason_ar', 'مرفوض: hello') "
        f"where tenant_id = '{world.tenant}' and event_type = 'flows.run_refused'")
    assert "hello" in await _stored_reasons(world) and "hello" in await _event_words(world)
    return world


def test_a_public_floor_refusal_stores_no_word_either(ready) -> None:  # noqa: F811
    async def body() -> None:
        async def arrange(world) -> None:
            inlet._floor_quoting(world)

        world = await inlet._refused(ready, "r8-public", is_private=False, arrange=arrange)
        world.ready = ready
        stored = await _stored_reasons(world)
        assert "hello" not in stored and stored.strip(), stored
        assert "hello" not in await _event_words(world)

    run(body())


def test_the_upgrade_clears_private_words_already_stored(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _public_refusal(ready, "r8-stored")
        # As the old code left a private one.
        await ready.migrator.execute(
            "update governor_decisions set action = 'conversations.send_private' "
            f"where tenant_id = '{world.tenant}' and floor_ids <> '{{}}'")
        await _repairs(world, "governor/migrations/0030_floor_words.sql")
        stored = await _stored_reasons(world)
        assert "hello" not in stored and stored.strip(), stored
        assert "hello" not in await _event_words(world)

    run(body())


# -- 7: "gone" survives a crash and a failed clearing ----------------------------------


async def _gone_world(ready, label: str):  # noqa: F811
    world = await repair._matrix_world(ready, label=label)

    async def reply(ctx, permit, account_id, target, content):
        raise ContentGone("The message no longer exists. لم تعد الرسالة موجودة.")

    world.sender.reply = reply
    world.ready = ready
    return world


async def _later(world) -> None:
    """The scheduled upkeep, twice: the words go and repeating changes nothing."""
    await world.flows._conversations.erase_due(world.ctx)
    assert await inlet._interaction(world) == "|true"
    await world.flows._conversations.erase_due(world.ctx)
    assert await inlet._interaction(world) == "|true"


def test_a_crash_before_the_clearing_does_not_lose_it(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _gone_world(ready, "r8-crash")

        async def dies(*args):
            raise RuntimeError("the worker stopped")

        real, world.flows._forget_gone = world.flows._forget_gone, dies
        with pytest.raises(RuntimeError):
            await repair._route_automatic(world)
        world.flows._forget_gone = real
        assert (await inlet._interaction(world)).endswith("|false")
        await _later(world)

    run(scenario())


def test_a_crash_before_the_journal_is_written_does_not_lose_it(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _gone_world(ready, "r8-crash-journal")

        async def dies(*args):
            raise RuntimeError("the worker stopped")

        world.flows._effects._journal.finish = dies
        with pytest.raises(RuntimeError):
            await repair._route_automatic(world)
        await _later(world)

    run(scenario())


def test_a_clearing_that_failed_is_tried_again(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _gone_world(ready, "r8-failed-clearing")
        store = world.flows._conversations
        real = store.mark_content_deleted

        async def fails(*args):
            store.mark_content_deleted = real
            raise RuntimeError("the database is away")

        store.mark_content_deleted = fails
        await repair._route_automatic(world)
        assert (await inlet._interaction(world)).endswith("|false")
        await _later(world)

    run(scenario())
