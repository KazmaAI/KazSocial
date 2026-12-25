"""What the platform said of the account or the message holds beside an unknown send.

The adapter raises it after a write that may have delivered, so the send ends
unknown. The account is still closed or marked, and a gone message cleared.
"""

from __future__ import annotations

import contextlib

import pytest

import test_round7_inlet as inlet
import test_round8_consent as consent
import test_round8_send as send
from dataclasses import replace
from datetime import datetime, timezone

from kazsocial.kernel import callguard
from kazsocial.kernel.errors import ContentGone, CredentialsRefused, PolicyRefused
from kazsocial.modules.conversations.ports import FetchResult, require_open
from kazsocial.modules.effects.ports import Outcome
from kazsocial.modules.runtime.services.host import Host
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

#: The write got no definite answer, or was answered with success.
_WRITES = pytest.mark.parametrize("status", [500, 200], ids=["lost", "answered"])


def _says_after_a_write(world, status: int, said: BaseException) -> None:
    async def reply(*_args):
        # What the client tells the guard of a request that left.
        callguard.current().departs(
            "POST", "https://example.invalid/send", {}, b"made up").answered(status)
        raise said

    world.sender.reply = reply


async def _outcomes(ready, account) -> str:  # noqa: F811
    """The publication's state and its effect's status."""
    return await consent._sql(ready, (
        "select string_agg(p.state || ':' || j.status, ',') from conv_publications p "
        "join effect_journal j on j.id = p.effect_id "
        f"where p.account_id = '{account}'"))


async def _account(ready, account) -> str:  # noqa: F811
    return await consent._sql(ready, (
        "select status || ':' || (withdrawn_at is not null)::text "
        f"from conv_accounts where id = '{account}'"))


@_WRITES
def test_a_withdrawal_heard_after_a_write_closes_the_account(ready, status) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._asking(ready, "public-reply", f"r9-said-gone-{status}")
        _says_after_a_write(world, status, consent._withdrawn())
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _outcomes(ready, world.account_id) == "outcome_unknown:unknown"
        assert await _account(ready, world.account_id) == "disconnected:true"

    run(body())


@_WRITES
def test_the_withdrawal_is_stored_with_the_note(ready, status) -> None:  # noqa: F811
    """The worker stops at the journal: the account is closed all the same."""
    async def body() -> None:
        world = await consent._asking(ready, "public-reply", f"r9-said-note-{status}")
        _says_after_a_write(world, status, consent._withdrawn())

        async def dies(*args, **kwargs):
            raise RuntimeError("the worker stopped")

        world.flows._effects._journal.finish = dies
        with pytest.raises(RuntimeError):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _account(ready, world.account_id) == "disconnected:true"

    run(body())


def test_a_noted_account_is_not_used_renewed_polled_or_sent_from(ready) -> None:  # noqa: F811
    """The note stops the account before the row is closed."""

    async def body() -> None:
        world = await consent._asking(ready, "public-reply", "r9-noted-open")
        asked: list = []

        class _Adapter:
            async def fetch_new(self, ctx, account_id, cursor):
                del ctx, cursor
                asked.append(account_id)
                return FetchResult(())

        class _Registry:
            def intake(self, network_id):
                del network_id
                return "polling"

            def network(self, network_id):
                del network_id
                return _Adapter()

        host = Host(_Registry(), world.store, world.flows)
        await host.poll(world.ctx, world.account_id)
        assert asked, "the open account was not polled, so the later check proves nothing"
        asked.clear()

        await world.store.note_platform_said(world.ctx, world.account_id)
        assert await consent._sql(ready, (
            "select coalesce(string_agg(said || ':' || (applied_at is not null)::text, ','), '') "
            f"from conv_platform_notes where account_id = '{world.account_id}'"
        )) == "withdrawn:false"
        assert await _account(ready, world.account_id) == "connected:false"
        loaded = await world.store.get_account(world.ctx, world.account_id)
        with pytest.raises(PolicyRefused):
            require_open(loaded)
        await host.poll(world.ctx, world.account_id)
        assert asked == []
        result = await world.flows.reply_now(
            world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []
        assert getattr(result, "outcome", None) is Outcome.REFUSED
        with pytest.raises(PolicyRefused):
            await world.store.save_account(world.ctx, replace(
                loaded, connected_at=datetime.now(timezone.utc), handle="renewed"))
        assert await _account(ready, world.account_id) == "disconnected:true"

    run(body())


@_WRITES
def test_a_refused_sign_in_heard_after_a_write_is_marked(ready, status) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._asking(ready, "public-reply", f"r9-said-sign-{status}")
        _says_after_a_write(world, status, CredentialsRefused("made up"))
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _outcomes(ready, world.account_id) == "outcome_unknown:unknown"
        assert await _account(ready, world.account_id) == "needs_reauth:false"

    run(body())


@_WRITES
def test_a_message_said_gone_after_a_write_is_cleared(ready, status) -> None:  # noqa: F811
    async def body() -> None:
        world = await send._gone_world(ready, f"r9-said-content-{status}")
        _says_after_a_write(world, status, ContentGone("made up"))
        await send.repair._route_automatic(world)
        assert await _outcomes(ready, world.account_id) == "outcome_unknown:unknown"
        assert await inlet._interaction(world) == "|true"

    run(body())


@pytest.mark.parametrize("ended", ["restricted", "stop switch"])
def test_a_send_ended_while_the_adapter_prepared_does_not_leave(ready, ended) -> None:  # noqa: F811
    """The question the flow service gives the guard asks what the hand-off asked."""
    async def body() -> None:
        world = await consent._asking(ready, "public-reply", f"r9-said-ask-{ended[:4]}")
        left = []

        async def reply(*_args):
            # What happens while the adapter fetches its credential.
            await consent._sql(ready, (
                "update conv_people set restricted = true "
                f"where account_id = '{world.account_id}' returning 'ok'"
            ) if ended == "restricted" else (
                "insert into kill_switches (id, tenant_id, scope, scope_id, engaged, engaged_at) "
                f"values (gen_random_uuid(), '{world.ctx.tenant_id}', 'tenant', "
                f"'{world.ctx.tenant_id}', true, now()) "
                "on conflict (tenant_id, scope, scope_id) do update set engaged = true "
                "returning 'ok'"
            ))
            departure = callguard.current().departs(
                "POST", "https://example.invalid/send", {}, b"made up")
            await departure.ask()
            left.append(departure)

        world.sender.reply = reply
        # The work is kept or refused, as at the hand-off: either way it is told.
        with contextlib.suppress(Exception):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert left == []
        assert await _outcomes(ready, world.account_id) == "failed:refused"

    run(body())
