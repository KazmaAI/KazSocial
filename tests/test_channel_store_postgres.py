"""The channel connection store: saved, read, routed by webhook digest, and its log."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

from test_start import ready, run  # noqa: F401 - ready is the fixture

_TENANT = "00000000-0000-7000-8000-00000000e201"


def _ctx():
    from kazmax.kernel.context import Actor, ActorKind, Context
    from kazmax.kernel.ids import TenantId

    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="channel-store",
    )


def test_a_connection_is_saved_routed_and_logged(ready: SimpleNamespace) -> None:
    run(_connection(ready))


async def _connection(ready: SimpleNamespace) -> None:
    from datetime import datetime, timezone

    from kazmax.kernel.ids import new_id
    from kazmax.modules.channels.adapters.store_postgres import PostgresChannelStore
    from kazmax.modules.channels.ports import (
        ChannelConnection, ChannelConnectionId, ChatType, IncomingMessage, MessageKind,
    )

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'channel-store', 'Store', 'متجر', 'company') on conflict (id) do nothing"
    )
    token, hook = new_id(), new_id()
    for ref, name in ((token, "token"), (hook, "hook")):
        await ready.migrator.execute(
            "insert into secret_refs (id, tenant_id, name, purpose) values "
            f"('{ref}', '{_TENANT}', '{name}', 'channel')"
        )
    ctx = _ctx()
    store = PostgresChannelStore({"database": ready.app})
    connection = ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="main",
        adapter="channel.telegram", bot_identity="bot-1",
        secret_refs={
            "bot_token": f"secret://{token}", "webhook_secret": f"secret://{hook}",
        },
    )
    saved = await store.create_connection(ctx, connection)
    assert saved.id == connection.id
    assert saved.secret_refs["bot_token"] == f"secret://{token}"
    assert saved.secret_refs["webhook_secret"] == f"secret://{hook}"
    assert saved.enabled is True
    found = await store.get_connection(ctx, connection.id)
    assert found.name == "main" and found.bot_identity == "bot-1"
    assert [item.id for item in await store.list_connections(ctx)] == [connection.id]
    assert await store.list_connections(ctx, "channel.telegram")
    assert await store.list_connections(ctx, "channel.other") == ()
    twin = await store.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.other", name="twin",
        adapter="channel.other", enabled=False,
    ))
    await store.delete_connection(ctx, twin.id)
    assert [item.id for item in await store.list_connections(ctx)] == [connection.id]

    message = IncomingMessage(
        kind=MessageKind.TEXT, chat_id="chat-1", chat_type=ChatType.DIRECT,
        sender_id="sender-1", external_id="message-1",
        received_at=datetime.now(timezone.utc), text="hello",
    )
    kept = await store.record_message(ctx, connection.id, message)
    assert kept is not None
    assert await store.record_message(ctx, connection.id, message) is None, "a replay stored twice"
    updated = await store.update_connection(ctx, ChannelConnection(
        id=connection.id, kind=connection.kind, name="renamed", adapter=connection.adapter,
        enabled=False,
    ))
    assert updated.name == "renamed" and updated.enabled is False
