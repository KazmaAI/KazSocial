"""The channel connection store: saved, read, routed by webhook digest, and its log."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

from test_start import ready, run  # noqa: F401 - ready is the fixture

_TENANT = "00000000-0000-7000-8000-00000000e201"


def _ctx():
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId

    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="channel-store",
    )


def _store(ready: SimpleNamespace):
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelStore
    from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes

    return PostgresChannelStore({
        "database": ready.app,
        "routes": PostgresTenantRoutes({"database": ready.app}),
        "registries": ready.started.registries,
    })


def test_a_connection_routes_by_its_webhook_digest_and_leaves_with_it(
    ready: SimpleNamespace,
) -> None:
    """Only the digest is stored, a closed module or connection does not route, and delete removes it."""
    run(_routed(ready))


async def _routed(ready: SimpleNamespace) -> None:
    import hashlib

    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
    from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
    from kazsocial.modules.storage.ports import RouteKind

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'channel-store', 'Store', 'متجر', 'company') on conflict (id) do nothing"
    )
    hook = new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{hook}', '{_TENANT}', 'route-hook', 'channel')"
    )
    ctx = _ctx()
    store = _store(ready)
    saved = await store.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="routed",
        adapter="channel.telegram", secret_refs={"webhook_secret": f"secret://{hook}"},
    ))
    key = saved.settings.get("webhook_key", "")
    assert key, "no webhook key was made"
    assert "webhook_key" not in (await store.get_connection(ctx, saved.id)).settings
    digest = hashlib.sha256(key.encode()).hexdigest()
    routes = PostgresTenantRoutes({"database": ready.app})
    assert await routes.resolve(RouteKind.CHANNEL_WEBHOOK, digest) == ctx.tenant_id
    stored = await ready.migrator.fetch_text(
        "select coalesce(string_agg(key, ' '), '') from tenant_routes "
        f"where tenant_id = '{_TENANT}'"
    )
    assert key not in stored and digest in stored, "the raw key was stored"
    # The channel module is not on yet: the key resolves, but nothing routes.
    assert await store.route(key) is None
    profiles = load_registered(ready.started.modules)
    sqls: list[str] = []
    apply_profile(
        profiles["profiles.personal"], profiles, ready.started.modules,
        ready.started.registries, _TENANT, sqls.append,
    )
    await ready.migrator.execute(sqls[0])
    routed = await store.route(key)
    assert routed is not None and routed[0] == ctx.tenant_id
    assert routed[1].id == saved.id and routed[1].adapter == "channel.telegram"
    assert await store.route("not-the-key") is None
    await store.update_connection(ctx, ChannelConnection(
        id=saved.id, kind=saved.kind, name=saved.name, adapter=saved.adapter,
        secret_refs={"webhook_secret": f"secret://{hook}"}, enabled=False,
    ))
    assert await store.route(key) is None, "a disabled connection routed"
    await ready.migrator.execute(f"update tenants set status = 'suspended' where id = '{_TENANT}'")
    try:
        await ready.migrator.execute(
            "update channel_connections set status = 'active' where id = '%s'" % saved.id
        )
        assert await store.route(key) is None, "an inactive organisation routed"
    finally:
        await ready.migrator.execute(f"update tenants set status = 'active' where id = '{_TENANT}'")
        await ready.migrator.execute(
            "update channel_connections set status = 'disabled' where id = '%s'" % saved.id
        )
    await store.delete_connection(ctx, saved.id)
    assert await routes.resolve(RouteKind.CHANNEL_WEBHOOK, digest) is None


def test_a_connection_is_saved_read_and_logged(ready: SimpleNamespace) -> None:
    run(_connection(ready))


def test_every_declared_connection_field_is_kept(ready: SimpleNamespace) -> None:
    """Adapter, settings, routing flags, locale and every secret reference read back as saved."""
    run(_fields(ready))


async def _fields(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.i18n import Locale
    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'channel-store', 'Store', 'متجر', 'company') on conflict (id) do nothing"
    )
    token, hook, other = new_id(), new_id(), new_id()
    for ref, name in ((token, "token2"), (hook, "hook2"), (other, "app2")):
        await ready.migrator.execute(
            "insert into secret_refs (id, tenant_id, name, purpose) values "
            f"('{ref}', '{_TENANT}', '{name}', 'channel')"
        )
    ctx = _ctx()
    store = _store(ready)
    connection = ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="kept-fields",
        adapter="channel.telegram.alt", bot_identity="bot-2",
        settings={"base_url": "http://127.0.0.1:1", "team": "desk"},
        secret_refs={
            "bot_token": f"secret://{token}", "webhook_secret": f"secret://{hook}",
            "app_secret": f"secret://{other}",
        },
        mention_gated=False, groups_allowed=True, linked_only=True,
        default_locale=Locale.AR,
    )
    saved = await store.create_connection(ctx, connection)
    for item in (saved, await store.get_connection(ctx, connection.id)):
        assert item.adapter == "channel.telegram.alt", "the adapter read back as the kind"
        assert {
            k: v for k, v in item.settings.items() if k != "webhook_key"
        } == {"base_url": "http://127.0.0.1:1", "team": "desk"}
        assert item.mention_gated is False
        assert item.groups_allowed is True
        assert item.linked_only is True
        assert item.default_locale is Locale.AR
        assert dict(item.secret_refs) == {
            "bot_token": f"secret://{token}", "webhook_secret": f"secret://{hook}",
            "app_secret": f"secret://{other}",
        }
    assert "webhook_key" not in (await store.get_connection(ctx, connection.id)).settings
    updated = await store.update_connection(ctx, ChannelConnection(
        id=connection.id, kind=connection.kind, name="kept-fields-2",
        adapter="channel.telegram.alt", settings={"team": "floor"},
        secret_refs={"webhook_secret": f"secret://{hook}"},
        mention_gated=True, groups_allowed=False, linked_only=True,
    ))
    assert updated.name == "kept-fields-2"
    assert dict(updated.settings) == {"team": "floor"}
    assert updated.mention_gated is True and updated.groups_allowed is False
    # An older row that names none of them reads back at the safe defaults.
    bare = new_id()
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, adapter) values "
        f"('{bare}', '{_TENANT}', 'channel.telegram', 'bare-fields', 'channel.telegram')"
    )
    old = await store.get_connection(ctx, ChannelConnectionId(bare))
    assert old.mention_gated is True and old.linked_only is True
    assert old.groups_allowed is False and old.default_locale is Locale.EN


async def _connection(ready: SimpleNamespace) -> None:
    from datetime import datetime, timezone

    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.channels.ports import (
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
    store = _store(ready)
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
