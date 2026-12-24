"""Round 8: an approval a platform demands, withdrawn consent, and a storage limit."""

from __future__ import annotations

from datetime import timedelta

import pytest

import test_gap_events as events
import test_gaps_receive as gaps
import test_inbound_events as inbound
import test_private_approval as private
import test_runtime_repair as repair
from kazsocial.kernel.errors import ConfigError, CredentialsRefused, PolicyRefused
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.conversations.ports import FloorVerdict
from kazsocial.modules.storage.ports import NotYet
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_PUBLIC = "governor.public_approval"
_WHY = Bilingual("The platform wants a person.", "المنصة تريد شخصا.")


def _floors(world, *, allowed: object = False, needs_person: object = True) -> None:
    """Every declared floor of the made-up network answers this from now on."""

    async def check(ctx, proposed):
        del ctx, proposed
        return tuple(
            FloorVerdict(floor, allowed, _WHY, needs_person) for floor in world.sender._floors)

    world.sender.check = check


async def _asking(ready, name: str, label: str):
    """A world with a desk whose organisation asks nobody."""
    world = await private._asking_world(ready, name, label)
    await private._set(world, "none")
    await private._set(world, "none", _PUBLIC)
    return world


async def _sql(ready, sql: str) -> str:
    return str(await ready.migrator.fetch_text(sql))


# -- A: a floor that wants a person -------------------------------------------


@pytest.mark.parametrize("name", ["public-reply", "private-reply"])
def test_a_floor_that_wants_a_person_holds_the_reply_of_an_organisation_set_to_none(
    ready, name,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await _asking(ready, name, f"r8-ask-{name}")
        _floors(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        await private._approve_and_resume(world)
        assert world.sender.sent == ["First wording."]

    run(body())


def test_an_automatic_flow_does_not_pass_a_floor_that_wants_a_person(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _asking(ready, "public-reply", "r8-ask-auto")
        _floors(world)
        await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "waiting_for_approval"

    run(body())


def test_a_policy_with_no_vote_does_not_satisfy_the_floor(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _asking(ready, "public-reply", "r8-ask-zero")
        await world.ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver) values "
            f"(gen_random_uuid(), '{world.tenant}', 'conversations.reply', 0, 0, false)")
        _floors(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        assert await _sql(ready, (
            "select count(*)::text from approval_requests where status = 'pending' "
            f"and required_approvals > 0 and tenant_id = '{world.tenant}'")) == "1"

    run(body())


def test_a_floor_that_starts_to_want_a_person_stops_a_send_decided_without_one(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await _asking(ready, "public-reply", "r8-ask-late")
        permit = world.governor.permit

        async def change_then_permit(ctx, decision_id):
            issued = await permit(ctx, decision_id)
            _floors(world)
            return issued

        world.governor.permit = change_then_permit
        await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []

    run(body())


@pytest.mark.parametrize("allowed, needs_person", [(True, True), (False, "yes"), (False, False)])
def test_a_verdict_of_a_wrong_shape_or_a_no_still_refuses(
    ready, allowed, needs_person,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await _asking(ready, "public-reply", f"r8-shape-{allowed}-{needs_person}")
        _floors(world, allowed=allowed, needs_person=needs_person)
        with pytest.raises(PolicyRefused):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == [] and world.desk.requests == []

    run(body())


# -- B: withdrawn consent ------------------------------------------------------

_STATUS = "select status from conv_accounts where id = '{}'"


def _withdrawn(text: str = "The owner withdrew consent. سُحبت الموافقة."):
    from kazsocial.kernel.errors import ConsentWithdrawn

    return ConsentWithdrawn(text)


async def _filled(ready, external: str = "acct"):
    """A world holding two people's words, one of whom opted out, and a draft."""
    world = await gaps._world(ready)
    await inbound._deliver(
        world, gaps._said("m1", private=False), gaps._said("m2", "stop", person="p2"))
    interaction = await world.store.interaction_by_external_id(world.ctx, world.account.id, "m1")
    world.draft = await gaps._drafted(ready, world, interaction)
    return world


async def _left(ready, world, account=None) -> tuple[str, str, str]:
    """Stored words, names and draft words of one account."""
    account = account or world.account.id
    return (
        await _sql(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{account}' and text <> ''")),
        await _sql(ready, (
            "select count(*)::text from conv_people "
            f"where account_id = '{account}' and (handle <> '' or display_name <> '')")),
        await _sql(ready, (
            "select count(*)::text from conv_draft_versions v join conv_drafts d "
            f"on d.id = v.draft_id where d.account_id = '{account}' and v.text <> ''")),
    )


def test_one_call_erases_an_accounts_people_and_keeps_their_request_to_stop(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await _filled(ready)
        other = await inbound._account(world.ctx, world.store, "acct-other")
        world.adapter.items = (
            inbound._message("o1", account="acct-other", text="kept", handle="bo"),)
        await world.host.webhook(world.ctx, other.id, {}, b"{}")
        assert await _left(ready, world) != ("0", "0", "0")
        await world.host.erase_account(world.ctx, world.account.id)
        assert await _left(ready, world) == ("0", "0", "0")
        assert await _left(ready, world, other.id) == ("1", "1", "0")
        assert await world.host.erase_account(world.ctx, world.account.id) == 0
        assert await world.host.erase_due(world.ctx) == 0
        await inbound._deliver(world, gaps._said("m3", "hello again", person="p2"))
        assert await events._tags(ready, world, "p2") == "never_reply"

    run(body())


def test_an_erasing_cut_short_is_finished_later(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await _filled(ready)
        monkeypatch.setattr(store_sql, "_ERASE_BATCH", 1)
        plain, calls = store_sql._delete_people, []

        async def once(session, ctx, account_id, found):
            calls.append(1)
            if len(calls) == 2:
                raise ConnectionError("cut")
            await plain(session, ctx, account_id, found)

        monkeypatch.setattr(store_sql, "_delete_people", once)
        with pytest.raises(Exception):
            await world.host.erase_account(world.ctx, world.account.id)
        assert await _left(ready, world) != ("0", "0", "0")
        await world.host.erase_due(world.ctx)
        assert await _left(ready, world) == ("0", "0", "0")

    run(body())


def _polls(world, failure: BaseException) -> None:
    async def fetch_new(ctx, account_id, cursor):
        del ctx, account_id, cursor
        raise failure

    world.adapter.fetch_new = fetch_new
    world.host._registry.mode = "polling"


def test_withdrawn_consent_at_a_poll_erases_and_takes_no_more(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _filled(ready)
        _polls(world, _withdrawn())
        await world.host.poll(world.ctx, world.account.id)
        assert await _left(ready, world) == ("0", "0", "0")
        assert await _sql(ready, _STATUS.format(world.account.id)) == "disconnected"
        world.host._registry.mode = "webhook"
        await inbound._deliver(world, gaps._said("late", "new words", person="p9"))
        assert await _left(ready, world) == ("0", "0", "0")

    run(body())


def test_an_expired_sign_in_erases_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _filled(ready)
        before = await _left(ready, world)
        _polls(world, CredentialsRefused("The token ran out."))
        await world.host.poll(world.ctx, world.account.id)
        await world.host.erase_due(world.ctx)
        assert await _left(ready, world) == before
        assert await _sql(ready, _STATUS.format(world.account.id)) == "needs_reauth"

    run(body())


def test_a_first_erasing_that_fails_is_done_at_the_next_run(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await _filled(ready)
        plain = store_sql._delete_people

        async def broken(session, ctx, account_id, found):
            del session, ctx, account_id, found
            raise ConnectionError("no answer")

        monkeypatch.setattr(store_sql, "_delete_people", broken)
        _polls(world, _withdrawn())
        await world.host.poll(world.ctx, world.account.id)
        assert await _left(ready, world) != ("0", "0", "0")
        assert await _sql(ready, _STATUS.format(world.account.id)) == "disconnected"
        monkeypatch.setattr(store_sql, "_delete_people", plain)
        await world.host.erase_due(world.ctx)
        assert await _left(ready, world) == ("0", "0", "0")

    run(body())


def test_withdrawn_consent_at_a_send_erases(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _asking(ready, "public-reply", "r8-send-withdrawn")

        async def reply(ctx, permit, account_id, in_reply_to, content):
            del ctx, permit, account_id, in_reply_to, content
            raise _withdrawn()

        world.sender.reply = reply
        with pytest.raises((NotYet, PolicyRefused)):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _left(ready, world, world.account_id) == ("0", "0", "0")
        assert await _sql(ready, _STATUS.format(world.account_id)) == "disconnected"

    run(body())


# -- C: a platform's storage limit --------------------------------------------


class _Limited(gaps._Net):
    CONTENT_MAX_AGE = timedelta(days=30)


async def _age(ready, table: str, account, where: str = "true") -> None:
    await ready.migrator.execute(
        f"update {table} set created_at = now() - interval '31 days' "
        f"where account_id = '{account}' and {where}")


@pytest.mark.parametrize("off", [False, True], ids=["on", "switched-off"])
@pytest.mark.parametrize("limited", [True, False], ids=["declared", "none"])
def test_words_older_than_a_platforms_limit_are_cleared(ready, limited, off) -> None:  # noqa: F811
    async def body() -> None:
        world = await _filled(ready)
        await inbound._deliver(world, gaps._said("m3", "new words", person="p2", private=False))
        account = world.account.id
        await _age(ready, "conv_interactions", account, "external_id <> 'm3'")
        await _age(ready, "conv_people", account)
        if off:
            await ready.migrator.execute(
                f"update conv_accounts set status = 'disconnected' where id = '{account}'")
            await ready.migrator.execute(
                "update profile_modules set enabled = false "
                f"where tenant_id = '{world.ctx.tenant_id}' and module_id = 'networks.x'")
        before = await _left(ready, world)
        runtime = gaps._runtime(ready, _Limited() if limited else gaps._Net())
        await runtime.worker._maintenance(world.ctx)
        if not limited:
            assert await _left(ready, world) == before
            return
        # The new message and its writer's name stay; the rest holds no word.
        assert await _left(ready, world) == ("1", "1", "0")
        assert await _sql(ready, (
            "select text from conv_interactions "
            f"where account_id = '{account}' and text <> ''")) == "new words"

    run(body())


def test_a_reply_waiting_on_cleared_words_ends_and_staff_are_told(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._asking_world(ready, "public-reply", "r8-limit-waiting")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        waiting = await private._run_of(world)

        async def age_and_clear(world) -> None:
            await _age(ready, "conv_interactions", world.account_id)
            await world.store.clear_content_older_than(world.ctx, "x.network", timedelta(days=30))

        await private._approve_and_resume(world, age_and_clear)
        assert world.sender.sent == []
        told = await private._told(world, waiting.id)
        assert len(told) == 1 and "longer than its platform allows" in told[0], told
        assert (await private._run_of(world)).status.value == "refused"

    run(body())


@pytest.mark.parametrize("value", [30, timedelta(0), timedelta(days=-1), True, "30d"])
def test_a_limit_that_is_not_a_positive_time_is_refused(value) -> None:
    from kazsocial.modules.runtime.services.registry import content_max_age

    adapter = type("Made", (), {"CONTENT_MAX_AGE": value})()
    with pytest.raises(ConfigError):
        content_max_age(adapter)
