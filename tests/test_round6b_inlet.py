"""Round 6, second pass, the inlet: opt-outs, polling, a module switched off,
edit ids, messages that cannot be read and refused credentials
(docs/progress-round6b-inlet.md).

The adapters are made up and name no platform.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import test_gap_events as events
import test_inbound_events as inbound
import test_private_approval as private
import test_runtime_repair as repair
from kazsocial.kernel.errors import DeliveryNotStarted, PolicyRefused
from kazsocial.modules.conversations.ports import AccountStatus, Visibility
from kazsocial.modules.storage.ports import CouldNotTell
from test_private_approval import ready, run  # noqa: F401  (the module fixture)


def _private(external: str, text: str, **more):
    item = inbound._message(external, text=text, kind="conversations.private_message", **more)
    return replace(item, visibility=Visibility.PRIVATE)


# -- intake-4: a private stop that opens with the account's handle -------------


@pytest.mark.parametrize("off", [False, True], ids=["taken-in", "account-off"])
@pytest.mark.parametrize("text", ["@acct stop", "@acct, @other توقف", "@acct cancel"])
def test_a_private_stop_after_the_handle_opts_out(ready, text, off) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        if off:
            await ready.migrator.execute(
                "update conv_accounts set status = 'disconnected' "
                f"where id = '{world.account.id}'")
        await inbound._deliver(world, _private("m1", text))
        assert await events._tags(ready, world) == "never_reply"

    run(body())


def test_a_private_message_that_only_names_the_account_opts_nobody_out(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await events._world(ready)
        await inbound._deliver(world, _private("m1", "@acct stop by tomorrow?"))
        assert await events._tags(ready, world) == ""

    run(body())


# -- intake-5 and 6: the poller keeps short waits and forgets who is gone ------


class _Quiet:
    """A host that claims nothing, and says when the next account is due."""

    def __init__(self) -> None:
        self._registry = SimpleNamespace(polled=lambda: {"x.network": 0.0})
        self.gate: asyncio.Event | None = None

    async def organisation_active(self, ctx):
        return True

    async def claim_polls(self, ctx, intervals, lease_s, limit):
        if self.gate is not None:
            await self.gate.wait()
        return (), 90.0  # what the database says of a row just claimed

    async def poll(self, ctx, account_id, *, database):
        return 0

    async def finish_poll(self, ctx, account_id, token, delay, failed):
        pass


def _ctx(name: str):
    return SimpleNamespace(tenant_id=name)


@pytest.mark.parametrize("claim_in_flight", [False, True], ids=["after", "during"])
def test_a_finished_poll_is_looked_at_when_it_is_next_due(claim_in_flight) -> None:
    from kazsocial.modules.runtime.services.poller import Poller

    async def body() -> None:
        host, ctx = _Quiet(), _ctx("org")
        poller = Poller(host, lambda: [ctx], interval_s=10, look_s=30.0)
        loop = asyncio.get_running_loop()
        if claim_in_flight:
            host.gate = asyncio.Event()
        claim = asyncio.create_task(poller._claim("org", ctx, {"x.network": 10.0}))
        if not claim_in_flight:
            await claim
        else:
            await asyncio.sleep(0.05)
        await poller._poll(ctx, "account", "token", 10.0, 0)
        if claim_in_flight:
            host.gate.set()
            await claim
        assert poller._look_at["org"] <= loop.time() + 10.0

    asyncio.run(body())


def test_a_removed_organisation_is_forgotten_by_the_poller() -> None:
    from kazsocial.modules.runtime.services.poller import Poller

    async def body() -> None:
        organisations = [_ctx("kept"), _ctx("gone")]
        poller = Poller(_Quiet(), lambda: list(organisations), look_s=30.0)
        poller.start()
        try:
            await asyncio.sleep(0.5)
            assert set(poller._look_at) == {"kept", "gone"}
            del organisations[1]
            await asyncio.sleep(2.5)
            assert set(poller._look_at) == {"kept"}
        finally:
            await poller.stop()

    asyncio.run(body())


# -- intake-7: a module switched off just as the work is handed ----------------


def test_work_handed_to_a_closed_account_is_kept(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await inbound._deliver(world, inbound._message("m1"), inbound._message("m2"))
        really = world.host.account_open

        async def closed(ctx, account_id):
            return False

        world.host.account_open = closed
        await inbound._drain(world)
        assert world.flows.ran == []
        for external in ("m1", "m2"):
            assert await inbound._work_status(ready, world, external) == "pending"
        world.host.account_open = really
        await inbound._drain(world)
        assert len(world.flows.ran) == 2

    run(body())


# -- an edit has its own id, and deleting it clears the words ------------------


def _edit(target: str, edit_id: str, text: str, *, person: str = "p1"):
    return inbound._message(
        target, text=text, person=person, edit_external_id=edit_id,
        edited_at=datetime.now(timezone.utc) + timedelta(seconds=1))


async def _deliver_each(world, *items) -> None:
    for item in items:
        await inbound._deliver(world, item)


@pytest.mark.parametrize("order", [
    ("message", "edit", "unsend"), ("message", "unsend", "edit"), ("unsend", "message", "edit"),
    ("unsend", "edit"), ("edit", "unsend"),
])
def test_a_deletion_of_an_edit_clears_the_message(ready, order) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        items = {
            "message": inbound._message("m1", text="first words"),
            "edit": _edit("m1", "e1", "edited words"), "unsend": inbound._unsend("e1"),
        }
        await _deliver_each(world, *(items[name] for name in order))
        assert await inbound._stored_text(ready, world, "m1") == "|true"
        assert await inbound._work_status(ready, world, "m1") == "cancelled"
        await inbound._drain(world)
        assert world.flows.ran == []

    run(body())


def test_an_edit_reported_while_the_account_is_off_is_remembered(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await inbound._deliver(world, inbound._message("m1", text="first words"))
        await ready.migrator.execute(
            f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await _deliver_each(world, _edit("m1", "e1", "first words"), inbound._unsend("e1"))
        assert await inbound._stored_text(ready, world, "m1") == "|true"

    run(body())


def test_another_persons_edit_gives_them_no_way_to_delete(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await _deliver_each(
            world, inbound._message("m1", text="mine"),
            _edit("m1", "e1", "theirs", person="p2"), inbound._unsend("e1"),
        )
        assert await inbound._stored_text(ready, world, "m1") == "mine|false"

    run(body())


# -- a message that cannot be read ---------------------------------------------


def _unreadable(external: str, **more):
    return inbound._message(external, text="ciphertext", unreadable=True, **more)


async def _stored(world, external: str):
    return await world.store.interaction_by_external_id(world.ctx, world.account.id, external)


def test_an_unreadable_message_is_shown_and_never_handed_on(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await inbound._deliver(world, _unreadable("m1"))
        found = await _stored(world, "m1")
        assert (found.unreadable, found.text) == (True, "")
        await inbound._drain(world)
        assert world.flows.ran == []

    run(body())


def test_an_edit_into_and_out_of_unreadable(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        later = datetime.now(timezone.utc) + timedelta(seconds=1)
        await inbound._deliver(world, inbound._message("m1", text="first words"))
        await inbound._deliver(world, _unreadable("m1", edited_at=later))
        found = await _stored(world, "m1")
        assert (found.unreadable, found.text) == (True, "")
        await inbound._drain(world)
        assert world.flows.ran == []
        await inbound._deliver(world, inbound._message(
            "m1", text="now readable", edited_at=later + timedelta(seconds=1)))
        found = await _stored(world, "m1")
        assert (found.unreadable, found.text) == (False, "now readable")
        await inbound._drain(world)
        assert len(world.flows.ran) == 1

    run(body())


def test_no_flow_drafts_for_an_unreadable_message(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, False, "unreadable-flow")
        await ready.migrator.execute(
            "update conv_interactions set unreadable = true, text = '' "
            f"where id = '{world.interaction.id}'")
        with pytest.raises(PolicyRefused) as refused:
            await repair._route_automatic(world)
        assert refused.value.policy_id == "flows.unreadable"
        assert world.sender.sent == []

    run(body())


# -- the platform refused the account's credentials ----------------------------


def _refused():
    from kazsocial.kernel.errors import CredentialsRefused

    return CredentialsRefused("Sign in again. سجّل الدخول مجددا.")


async def _status(world, account_id) -> str:
    return (await world.store.get_account(world.ctx, account_id)).status.value


async def _sign_in(world, account_id) -> None:
    account = await world.store.get_account(world.ctx, account_id)
    await world.store.save_account(world.ctx, replace(
        account, status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc) + timedelta(seconds=1)))


async def _sign_in_told(ready, ctx) -> int:
    return int(await ready.migrator.fetch_text(
        "select count(*)::text from domain_events "
        "where event_type = 'conversations.account_status_changed' "
        f"and tenant_id = '{ctx.tenant_id}'"))


class _Polls(inbound._Net):
    fault: BaseException | None = None

    async def fetch_new(self, ctx, account_id, cursor):
        if self.fault is not None:
            raise self.fault
        return await super().fetch_new(ctx, account_id, cursor)


def test_a_refused_poll_asks_for_a_sign_in_once_and_resumes(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready, "polling")
        adapter = world.host._registry.adapter = _Polls()
        adapter.fault = DeliveryNotStarted("No network.")
        with pytest.raises(DeliveryNotStarted):
            await world.host.poll(world.ctx, world.account.id)
        assert await _status(world, world.account.id) == "connected"
        adapter.fault = _refused()
        await world.host.poll(world.ctx, world.account.id)
        await world.host.poll(world.ctx, world.account.id)
        assert await _status(world, world.account.id) == "needs_reauth"
        assert await _sign_in_told(ready, world.ctx) == 1
        claimed, _due = await world.host.claim_polls(world.ctx, {"x.network": 60.0}, 90.0, 10)
        assert claimed == ()
        await _sign_in(world, world.account.id)
        claimed, _due = await world.host.claim_polls(world.ctx, {"x.network": 60.0}, 90.0, 10)
        assert len(claimed) == 1
        adapter.fault, adapter.items = None, (inbound._message("m1"),)
        await world.host.poll(world.ctx, world.account.id)
        await inbound._drain(world)
        assert len(world.flows.ran) == 1

    run(body())


def test_a_refusal_of_the_old_sign_in_does_not_undo_a_new_one(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready, "polling")

        class _Late(_Polls):
            async def fetch_new(self, ctx, account_id, cursor):
                await _sign_in(world, account_id)
                raise _refused()

        world.host._registry.adapter = _Late()
        await world.host.poll(world.ctx, world.account.id)
        assert await _status(world, world.account.id) == "connected"
        assert await _sign_in_told(ready, world.ctx) == 0

    run(body())


def test_a_delivery_waits_while_the_account_needs_a_sign_in(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await ready.migrator.execute(
            f"update conv_accounts set status = 'needs_reauth' where id = '{world.account.id}'")
        await inbound._deliver(world, inbound._message("m1", text="kept"))
        assert await inbound._stored_text(ready, world, "m1") == "kept|false"
        await inbound._drain(world)
        assert world.flows.ran == []
        assert await inbound._work_status(ready, world, "m1") == "pending"
        await _sign_in(world, world.account.id)
        await inbound._drain(world)
        assert len(world.flows.ran) == 1

    run(body())


async def _resume_now(world) -> None:
    await world.ready.migrator.execute(
        "update domain_events set next_attempt_at = now() "
        f"where tenant_id = '{world.tenant}' and status = 'pending'")
    await world.flows._resume_completed(world.ctx)


@pytest.mark.parametrize("when", ["at-the-send", "before-the-resume"])
def test_an_approved_reply_waits_for_the_sign_in(ready, when) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._asking_world(ready, "public-reply", f"signin-{when}")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        sends = world.sender.reply
        tried = []

        async def refuses(*args):
            tried.append(1)
            raise _refused()

        async def signed_out(world):
            await world.ready.migrator.execute(
                "update conv_accounts set status = 'needs_reauth' "
                f"where id = '{world.account_id}'")

        world.sender.reply = refuses
        await private._approve_and_resume(
            world, signed_out if when == "before-the-resume" else None)
        await _resume_now(world)
        assert len(tried) == (1 if when == "at-the-send" else 0)
        assert await _status(world, world.account_id) == "needs_reauth"
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        if when == "at-the-send":
            assert await _sign_in_told(ready, world.ctx) == 1
        world.sender.reply = sends
        await _sign_in(world, world.account_id)
        await _resume_now(world)
        assert world.sender.sent == ["First wording."]
        assert (await private._run_of(world)).status.value == "done"

    run(body())


def test_an_automatic_reply_waits_for_the_sign_in(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, False, "signin-auto")
        sends = world.sender.reply

        async def refuses(*args):
            raise _refused()

        world.sender.reply = refuses
        with pytest.raises(CouldNotTell):
            await repair._route_automatic(world)
        assert await _status(world, world.account_id) == "needs_reauth"
        assert await world.flows._store.runs_for_interaction(
            world.ctx, world.interaction.id) in ((), [])
        # Still signed out: nothing is recorded as refused.
        with pytest.raises(CouldNotTell):
            await repair._route_automatic(world)
        world.sender.reply = sends
        await _sign_in(world, world.account_id)
        await repair._route_automatic(world)
        assert world.sender.sent == ["A drafted reply."]

    run(body())
