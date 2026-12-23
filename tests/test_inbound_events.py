"""Platform events, per-account webhook secrets and reply tokens, on Postgres.

The adapter here is made up and names no platform. It declares its own event
kinds, as a module does; nothing is guessed from a kind's name.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

import test_runtime_repair as repair
import test_text_survival as survival
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId, WorkspaceId, new_id
from kazmax.modules.conversations.adapters.postgres import PostgresConversationStore
from kazmax.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    EventEffect,
    FetchResult,
    NetworkId,
    ReceivedInteraction,
    Visibility,
)
from kazmax.modules.profiles.services.profiles import apply_profile, load_registered
from kazmax.modules.runtime.services.host import Host
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_NET = NetworkId("x.network")


class _Net:
    """A made-up adapter: the items it hands over are the test's."""

    EVENT_EFFECTS = {"made.unsend": EventEffect.DELETES}

    def __init__(self) -> None:
        self.items: tuple = ()
        self.config: dict = {}

    async def verify_webhook(self, headers, body) -> bool:
        del headers, body
        return True

    async def receive(self, headers, body):
        del headers, body
        return tuple(self.items)

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        return FetchResult(interactions=tuple(self.items), cursor="next")


class _Routes:
    def __init__(self, adapter, mode: str) -> None:
        self.adapter, self.mode = adapter, mode

    def intake(self, network_id):
        del network_id
        return self.mode

    def network(self, network_id):
        del network_id
        return self.adapter


async def _org(ready):
    """A new organisation with the network module on, and its store."""
    tenant, workspace = str(uuid4()), str(uuid4())
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'in-{tenant[:12]}', 'In', 'وارد', 'individual')")
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')")
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, tenant, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="inbound", workspace_id=UUID(workspace),
    )
    store = PostgresConversationStore({"database": ready.app}, registries=ready.started.registries)
    return ctx, store


async def _account(ctx, store, external: str = "acct", **more) -> ConnectedAccount:
    account_id = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(ctx.workspace_id),
        network=_NET, external_id=external, handle=external, status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc), **more,
    ))
    return await store.get_account(ctx, account_id)


async def _world(ready, mode: str = "webhook"):
    ctx, store = await _org(ready)
    account = await _account(ctx, store)
    adapter, flows = _Net(), repair._Flows()
    host = Host(_Routes(adapter, mode), store, flows)
    return SimpleNamespace(
        ctx=ctx, store=store, account=account, adapter=adapter, flows=flows, host=host,
    )


def _message(external: str, *, account: str = "acct", text: str = "hello", person: str = "p1",
             kind: str = "conversations.mention", at: datetime | None = None, **more):
    return ReceivedInteraction(
        network=_NET, external_account_id=account, kind=kind, external_id=external,
        external_user_id=person, occurred_at=at or datetime.now(timezone.utc),
        visibility=Visibility.PUBLIC, text=text, **more,
    )


def _unsend(target: str, *, account: str = "acct"):
    return _message(target, account=account, text="", kind="made.unsend")


async def _deliver(world, *items) -> None:
    world.adapter.items = items
    await world.host.webhook(world.ctx, world.account.id, {}, b"{}")


def _where(world, external: str) -> str:
    return f"account_id = '{world.account.id}' and external_id = '{external}'"


async def _stored_text(ready, world, external: str) -> str:
    return await ready.migrator.fetch_text(
        "select text || '|' || (deleted_on_network_at is not null)::text "
        f"from conv_interactions where {_where(world, external)}")


async def _tombstones(ready, world) -> str:
    return await ready.migrator.fetch_text(
        "select count(*)::text from conv_network_deletions "
        f"where account_id = '{world.account.id}'")


async def _work_status(ready, world, external: str) -> str:
    return await ready.migrator.fetch_text(
        "select w.status from conv_intake_work w join conv_interactions i "
        f"on i.id = w.interaction_id where i.{_where(world, external).replace(' and ', ' and i.')}")


# -- item 1: a platform's deletion is recorded while running ------------------


@pytest.mark.parametrize("mode", ["webhook", "polling"])
def test_a_reported_deletion_clears_the_message_and_cancels_its_work(ready, mode) -> None:
    async def body() -> None:
        world = await _world(ready, mode)
        for items in ((_message("m1"),), (_unsend("m1"),)):
            world.adapter.items = items
            if mode == "webhook":
                await world.host.webhook(world.ctx, world.account.id, {}, b"{}")
            else:
                await world.host.poll(world.ctx, world.account.id)
        assert await _stored_text(ready, world, "m1") == "|true"
        assert await _tombstones(ready, world) == "1"
        assert await _work_status(ready, world, "m1") == "cancelled"
        await repair._work(world.ctx, world.host, world.flows)
        assert world.flows.ran == []
        # The same deletion again is one deletion.
        if mode == "webhook":
            await _deliver(world, _unsend("m1"))
        else:
            await world.host.poll(world.ctx, world.account.id)
        assert await _tombstones(ready, world) == "1"

    run(body())


def test_a_deletion_closes_the_draft_and_the_card_and_tells_staff(ready) -> None:
    async def body() -> None:
        world, case = await survival._case(ready)
        account = await ready.migrator.fetch_text(
            f"select account_id::text from conv_interactions where id = '{case['interaction']}'")
        adapter = _Net()
        adapter.items = (_unsend("post-erase", account="acct-erase"),)
        host = Host(_Routes(adapter, "webhook"), world.store, world.flows)
        await host.webhook(world.ctx, ConnectedAccountId(UUID(account)), {}, b"{}")

        state = await survival._state(ready, case)
        survival._assert_erased(state)
        told = await ready.migrator.fetch_text(
            "select count(*)::text from domain_events where event_type = 'flows.run_refused' "
            f"and aggregate_id = '{case['run']}'")
        assert told == "1"

    run(body())


def test_an_unknown_id_is_harmless_and_wins_when_its_message_arrives_later(ready) -> None:
    async def body() -> None:
        world = await _world(ready)
        await _deliver(world, _message("kept"))
        await _deliver(world, _unsend("late"))
        assert await _stored_text(ready, world, "kept") == "hello|false"
        await _deliver(world, _message("late"))
        assert await _stored_text(ready, world, "late") == "|true"
        assert await _work_status(ready, world, "late") == "cancelled"
        # A deletion and its message in one delivery.
        await _deliver(world, _unsend("both"), _message("both"))
        assert await _stored_text(ready, world, "both") == "|true"
        await repair._work(world.ctx, world.host, world.flows)
        assert len(world.flows.ran) == 1

    run(body())


def test_a_deletion_stays_inside_its_account_and_organisation(ready) -> None:
    async def body() -> None:
        first, second = await _world(ready), await _world(ready)
        other = await _account(first.ctx, first.store, "acct-two")
        sibling = SimpleNamespace(**{**vars(first), "account": other})
        await _deliver(first, _message("same"))
        await _deliver(second, _message("same"))
        await _deliver(sibling, _message("same", account="acct-two"))
        await _deliver(first, _unsend("same"))
        assert await _stored_text(ready, first, "same") == "|true"
        assert await _stored_text(ready, sibling, "same") == "hello|false"
        assert await _stored_text(ready, second, "same") == "hello|false"
        # A report that names another account is refused whole.
        with pytest.raises(Exception, match="another account"):
            await _deliver(second, _unsend("same", account="someone-else"))
        assert await _stored_text(ready, second, "same") == "hello|false"
        with pytest.raises(Exception):
            await first.store.mark_content_deleted(
                first.ctx, second.account.id, "same", datetime.now(timezone.utc))
        assert await _stored_text(ready, second, "same") == "hello|false"

    run(body())


def test_a_deletion_that_could_not_be_written_is_read_again(ready) -> None:
    async def body() -> None:
        world = await _world(ready, "polling")
        world.adapter.items = (_message("m9"),)
        await world.host.poll(world.ctx, world.account.id)
        before = await ready.migrator.fetch_text(
            "select cursor from conv_intake_cursors "
            f"where account_id = '{world.account.id}'")
        await ready.migrator.execute(
            "create function made_refuse() returns trigger language plpgsql as "
            "$$ begin raise exception 'made failure'; end; $$")
        await ready.migrator.execute(
            "create trigger made_refuse before insert on conv_network_deletions "
            "for each row execute function made_refuse()")
        try:
            world.adapter.items = (_unsend("m9"),)

            async def fetch(ctx, account_id, cursor):
                return FetchResult(interactions=world.adapter.items, cursor="past-it")

            world.adapter.fetch_new = fetch
            with pytest.raises(Exception, match="made failure"):
                await world.host.poll(world.ctx, world.account.id)
        finally:
            await ready.migrator.execute("drop trigger made_refuse on conv_network_deletions")
            await ready.migrator.execute("drop function made_refuse()")
        assert await ready.migrator.fetch_text(
            "select cursor from conv_intake_cursors "
            f"where account_id = '{world.account.id}'") == before
        await world.host.poll(world.ctx, world.account.id)
        assert await _stored_text(ready, world, "m9") == "|true"

    run(body())


def test_a_deletion_is_recorded_while_the_account_is_off(ready) -> None:
    async def body() -> None:
        world = await _world(ready)
        await _deliver(world, _message("m1"))
        await ready.migrator.execute(
            f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await _deliver(world, _unsend("m1"), _message("m2"))
        assert await _stored_text(ready, world, "m1") == "|true"
        assert await ready.migrator.fetch_text(
            "select count(*)::text from conv_interactions "
            f"where {_where(world, 'm2')}") == "0"

    run(body())


def test_the_store_marks_content_deleted_and_counts_what_it_touched(ready) -> None:
    async def body() -> None:
        world = await _world(ready)
        await _deliver(world, _message("m1"))
        at = datetime.now(timezone.utc) + timedelta(days=30)
        assert await world.store.mark_content_deleted(world.ctx, world.account.id, "m1", at) == 1
        assert await world.store.mark_content_deleted(world.ctx, world.account.id, "m1", at) == 0
        assert await world.store.mark_content_deleted(world.ctx, world.account.id, "no", at) == 0
        assert await _stored_text(ready, world, "m1") == "|true"

    run(body())
