"""Intake and worker faults: a passing fault never erases, drops or starves work.

Each test states a failure a review reproduced. The database tests use the
real schema and real row-level security; the worker tests use a fake host and
count tasks and units, never elapsed time.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId, new_id
from kazmax.modules.conversations.adapters.postgres import PostgresConversationStore
from kazmax.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    NetworkId,
    ReceivedInteraction,
    Visibility,
)
from kazmax.modules.profiles.services.profiles import apply_profile, load_registered
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.storage.adapters.postgres import PostgresDatabase
from test_runtime_repair import _APP_REF, _REF, _Flows, _Poll, _Registry, ready, run  # noqa: F401


# -- the database world -----------------------------------------------------------


async def _org(ready: SimpleNamespace, database=None):
    """A new organisation with the personal profile and one connected account."""
    tenant, workspace = uuid4(), uuid4()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'f-{tenant.hex[:12]}', 'Faults', 'أعطال', 'individual')"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')"
    )
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, str(tenant), sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    ctx = Context(
        tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="faults", workspace_id=workspace,
    )
    store = PostgresConversationStore(
        {"database": database or ready.app}, registries=ready.started.registries,
    )
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=workspace,
        network=NetworkId("x.network"), external_id="acct-1", handle="madeup",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
    ))
    return ctx, store, account


def _item(external_id, text="a made-up private question", *, private=True, **changes):
    values = dict(
        network=NetworkId("x.network"), external_account_id="acct-1",
        kind="conversations.private_message" if private else "conversations.mention",
        external_id=external_id, external_user_id=f"p-{external_id}",
        occurred_at=datetime.now(timezone.utc),
        visibility=Visibility.PRIVATE if private else Visibility.PUBLIC,
        text=text, handle="h", display_name="N", language="en",
    )
    values.update(changes)
    return ReceivedInteraction(**values)


async def _work_row(ready, ctx, external_id) -> str:
    return await ready.migrator.fetch_text(
        "select i.text || '|' || w.status || '|' || w.attempts from conv_interactions i "
        "join conv_intake_work w on w.interaction_id = i.id "
        f"where i.tenant_id = '{ctx.tenant_id}' and i.external_id = '{external_id}'"
    )


@asynccontextmanager
async def _profile_reads_time_out(ready, ctx):
    """A real fault: another connection holds the profile lock and the reader times out.

    Yields a conversation store on its own connections, so only they carry the
    500 ms statement timeout.
    """
    import psycopg

    await ready.migrator.execute("alter role kazmax_app set statement_timeout = '500ms'")
    database = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": ready.vault})
    admin = await psycopg.AsyncConnection.connect(ready.vault._values[_REF])
    try:
        async with admin.transaction():
            await admin.execute("select kazmax_profile_lock(%s)", (ctx.tenant_id,))
            yield PostgresConversationStore(
                {"database": database}, registries=ready.started.registries,
            )
    finally:
        await admin.close()
        await database.close()
        await ready.migrator.execute("alter role kazmax_app reset statement_timeout")


# -- 1 and 2: closed and could-not-tell are different ------------------------------


def test_a_profile_read_error_keeps_the_message_and_retries(ready) -> None:
    """A statement timeout on the profile read released the private text and finished the work."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        flows = _Flows()
        poll = _Poll((_item("dm-1"),))
        await Host(_Registry(poll), store, flows).poll(ctx, account)
        async with _profile_reads_time_out(ready, ctx) as slow:
            assert await Host(_Registry(poll), slow, flows).drain(ctx, account) == 0
        assert flows.ran == []
        assert await _work_row(ready, ctx, "dm-1") == "a made-up private question|pending|1"
        later = await ready.migrator.fetch_text(
            "select (next_attempt_at > queued_at)::text from conv_intake_work "
            f"where tenant_id = '{ctx.tenant_id}'"
        )
        assert later == "true"
        await ready.migrator.execute(
            "update conv_intake_work set next_attempt_at = null "
            f"where tenant_id = '{ctx.tenant_id}'"
        )
        assert await Host(_Registry(poll), store, flows).drain(ctx, account) == 1
        assert len(flows.ran) == 1

    run(scenario())


class _Webhook(_Registry):
    """A webhook network that reports the items it was given."""

    def __init__(self, items) -> None:
        super().__init__(self)
        self.items = items

    def intake(self, network_id: str) -> str:
        del network_id
        return "webhook"

    async def verify_webhook(self, headers, body) -> bool:
        del headers, body
        return True

    async def receive(self, headers, body):
        del headers, body
        return tuple(self.items)


def test_a_webhook_that_could_not_be_stored_is_not_accepted(ready) -> None:
    """The same swallowed error answered success, so the platform never delivered it again."""

    async def scenario() -> None:
        ctx, store, account = await _org(ready)
        hook = _Webhook((_item("hook-1"),))
        async with _profile_reads_time_out(ready, ctx) as slow:
            with pytest.raises(Exception) as raised:
                await Host(hook, slow, _Flows()).webhook(ctx, account, {}, b"{}")
        assert "private question" not in str(raised.value)
        assert await _work_row(ready, ctx, "hook-1") == ""
        # The platform delivers it again, and it is stored.
        await Host(hook, store, _Flows()).webhook(ctx, account, {}, b"{}")
        assert await _work_row(ready, ctx, "hook-1") == "a made-up private question|pending|0"

    run(scenario())
