"""Three small debts: the link code's declared lifetime, the counted rate limits, the message history.

Real Postgres for the stores, through ``test_start.ready``. Content is made up.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from test_start import ready, run  # noqa: F401 - ready is the fixture


def _ctx(tenant: str):
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId

    return Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="small-debts",
    )


async def _tenant(ready: SimpleNamespace, tenant: str, slug: str) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', '{slug}', '{slug}', '{slug}', 'company') on conflict (id) do nothing"
    )


async def _member(ready: SimpleNamespace, tenant: str) -> str:
    from kazsocial.kernel.ids import new_id

    user, member = new_id(), new_id()
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{member}@madeup.test', '{member}@madeup.test', 'member') "
        "on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'member') on conflict (id) do nothing"
    )
    return member


async def _connection(ready: SimpleNamespace, tenant: str, kind: str) -> str:
    from kazsocial.kernel.ids import new_id

    connection = new_id()
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, status) values "
        f"('{connection}', '{tenant}', '{kind}', '{kind}-{connection}', 'disabled') "
        "on conflict (id) do nothing"
    )
    return connection


async def _setting(ready: SimpleNamespace, tenant: str, key: str, value: str) -> None:
    from kazsocial.kernel.ids import new_id

    await ready.migrator.execute(
        "insert into tenant_settings (id, tenant_id, key, value) values "
        f"('{new_id()}', '{tenant}', '{key}', '{value}'::jsonb) "
        "on conflict (tenant_id, key) do update set value = excluded.value"
    )


async def _value(ready: SimpleNamespace, ctx, sql: str, params=()):
    return await ready.app.transaction(ctx, lambda session: session.fetch_value(sql, params))


def _slack_registries():
    """The real Slack declarations for its channel option and its link-code setting."""
    from kazsocial.kernel.registry import Registered, Registries, RegistryKind
    from kazsocial_slack_channel.settings import SETTINGS as SLACK_SETTINGS

    slack = next(item for item in SLACK_SETTINGS if item.id == "slack.link.code_minutes")
    return Registries((
        Registered(RegistryKind.OPTIONS, "slack.channel", "slack.channel", SimpleNamespace()),
        Registered(RegistryKind.OPTIONS, "channel.telegram", "channels", SimpleNamespace()),
        Registered(RegistryKind.SETTINGS, slack.id, "slack.channel", slack),
    ))


def test_a_link_code_follows_the_modules_declared_minutes(ready: SimpleNamespace) -> None:
    run(_code_minutes(ready))


async def _code_minutes(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.profiles.adapters.settings import OrganisationSettings

    registries = _slack_registries()
    tenants = {
        "declared": "00000000-0000-7000-8000-00000000e301",
        "above": "00000000-0000-7000-8000-00000000e302",
        "unset": "00000000-0000-7000-8000-00000000e303",
        "broken": "00000000-0000-7000-8000-00000000e304",
        "other": "00000000-0000-7000-8000-00000000e305",
    }
    for name, tenant in tenants.items():
        await _tenant(ready, tenant, f"codes-{name}")
    await _setting(ready, tenants["declared"], "slack.link.code_minutes", "5")
    await _setting(ready, tenants["above"], "slack.link.code_minutes", "20")
    await _setting(ready, tenants["broken"], "slack.link.code_minutes", '"soon"')
    reader = OrganisationSettings(
        {"database": ready.app, "modules": (), "module_id": "slack.channel"},
        registries=registries,
    )
    store = PostgresChannelLinks(
        {"database": ready.app, "registries": registries, "settings": reader},
    )

    async def issued(tenant: str, kind: str = "slack.channel"):
        member = await _member(ready, tenant)
        connection = await _connection(ready, tenant, kind)
        before = datetime.now(timezone.utc)
        code = await store.issue_code(_ctx(tenant), member, kind, connection)
        return code, before

    def minutes(code, before) -> float:
        return (code.expires_at - before).total_seconds() / 60

    code, before = await issued(tenants["declared"])
    assert 4.8 <= minutes(code, before) <= 5.2, minutes(code, before)
    stored = await ready.migrator.fetch_text(
        "select to_char(code_expires_at - now(), 'HH24:MI') from channel_links "
        "where verification_code_hash is not null "
        f"and tenant_id = '{tenants['declared']}'"
    )
    assert stored in ("00:04", "00:05"), stored

    # Never longer than the store's own upper bound, whatever the setting says.
    code, before = await issued(tenants["above"])
    assert 14.8 <= minutes(code, before) <= 15.2, minutes(code, before)

    # A module that declares no such setting keeps the upper bound.
    code, before = await issued(tenants["other"], kind="channel.telegram")
    assert 14.8 <= minutes(code, before) <= 15.2, minutes(code, before)

    # Declared but not set: no value applies, so no code is made.
    with pytest.raises(ConfigError):
        await issued(tenants["unset"])

    # A value that is not a positive whole number refuses: no code is made.
    from kazsocial.modules.profiles.ports import SettingRefused

    with pytest.raises(SettingRefused):
        await issued(tenants["broken"])
    for tenant in (tenants["unset"], tenants["broken"]):
        count = await ready.migrator.fetch_text(
            f"select count(*) from channel_links where tenant_id = '{tenant}'"
        )
        assert count == "0", "a code was made from a setting that cannot be read"

    # A store with no module information keeps the upper bound.
    plain = PostgresChannelLinks({"database": ready.app})
    member = await _member(ready, tenants["other"])
    connection = await _connection(ready, tenants["other"], "slack.channel")
    before = datetime.now(timezone.utc)
    code = await plain.issue_code(_ctx(tenants["other"]), member, "slack.channel", connection)
    assert 14.8 <= minutes(code, before) <= 15.2, minutes(code, before)


def test_no_channel_store_code_names_a_platform() -> None:
    source = (
        Path(__file__).resolve().parents[1]
        / "src" / "kazsocial" / "modules" / "channels" / "adapters" / "store_postgres.py"
    ).read_text(encoding="utf-8")
    assert "slack" not in source.lower()
    assert "link.code_minutes" in source


# --- the Bluesky example counts its own rate limits -----------------------------

_BSKY = Path(__file__).resolve().parents[1] / "examples" / "bluesky" / "kazsocial_bluesky_network"
_CLOCK = datetime(2026, 12, 23, 10, 7, 30, tzinfo=timezone.utc)


class _Limits:
    """Stands in for the adapter's module-scoped SettingReader."""

    def __init__(self, values: dict[str, object]) -> None:
        self.values = dict(values)

    async def value(self, ctx, setting_id: str):
        del ctx
        if setting_id not in self.values:
            from kazsocial.kernel.i18n import Bilingual
            from kazsocial.modules.profiles.ports import SettingRefused

            raise SettingRefused(
                Bilingual("That setting is not declared.", "هذا الإعداد غير معلن."),
                reason="setting_unknown",
            )
        return self.values[setting_id]


class _Http:
    """Stands in for HttpClientPort. Records the request; opens no socket."""

    def __init__(self, body: bytes = b'{"external_id": "made-up-1"}', headers=None, status=200):
        self.calls: list[object] = []
        self.body = body
        self.headers = dict(headers or {})
        self.status = status

    async def request(self, ctx, request):
        del ctx
        self.calls.append(request)
        return SimpleNamespace(status=self.status, headers=self.headers, body=self.body)


def _permit(ctx, account):
    from kazsocial.kernel.permit import Permit

    issued = datetime.now(timezone.utc) - timedelta(seconds=5)
    return Permit(  # type: ignore[arg-type]
        id=uuid4(), tenant_id=ctx.tenant_id, action="conversations.reply",
        network="bluesky.network", account=str(account), decision_id=uuid4(),
        issued_at=issued, expires_at=issued + timedelta(seconds=25),
    )


def _adapter(http, limits, database, now=_CLOCK):
    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    return BlueskyNetwork({
        "http": http, "base_url": "http://127.0.0.1", "allow_private": True,
        "database": database, "settings": _Limits(limits), "now": lambda: now,
    })


async def _bluesky_schema(ready: SimpleNamespace) -> None:
    exists = await ready.migrator.fetch_text(
        "select to_regclass('public.bluesky_notes') is not null"
    )
    if exists not in ("t", "true"):
        for name in ("0001_notes.sql", "0002_rate_counts.sql"):
            await ready.migrator.execute(
                (_BSKY / "migrations" / name).read_text(encoding="utf-8")
            )
    # The deployment grants the app role its access; this test setup does it here.
    await ready.migrator.execute(
        "grant select, insert, update, delete on bluesky_rate_counts, bluesky_notes to kazsocial_app"
    )


async def _account(ready: SimpleNamespace, tenant: str, slug: str) -> str:
    from kazsocial.kernel.ids import new_id

    workspace, account = new_id(), new_id()
    await _tenant(ready, tenant, slug)
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', '{slug}', '{slug}', '{slug}') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into conv_accounts "
        "(id, tenant_id, workspace_id, network, external_id, handle, connected_at) values "
        f"('{account}', '{tenant}', '{workspace}', 'bluesky.network', 'did:{slug}', "
        f"'{slug}', now()) on conflict (id) do nothing"
    )
    return account


def test_the_rate_limits_are_counted_in_the_database_for_every_one(ready: SimpleNamespace) -> None:
    run(_counted(ready))


async def _counted(ready: SimpleNamespace) -> None:
    from kazsocial_bluesky_network.ports import RateLimited

    await _bluesky_schema(ready)
    tenant = "00000000-0000-7000-8000-00000000e401"
    ctx = _ctx(tenant)
    account = await _account(ready, tenant, "counted")
    content = SimpleNamespace(text="hello", extras={})
    limits = {
        "bluesky.write.points_per_hour": 5,
        "bluesky.write.points_per_day": 35000,
        "bluesky.api.requests_per_5_min": 3000,
    }
    first_http, second_http = _Http(), _Http()
    first = _adapter(first_http, limits, ready.app)
    second = _adapter(second_http, limits, ready.app)
    await first.reply(ctx, _permit(ctx, account), account, "note-1", content)
    assert len(first_http.calls) == 1
    # Another adapter, with nothing in memory, sees the same count.
    with pytest.raises(RateLimited) as caught:
        await second.reply(ctx, _permit(ctx, account), account, "note-2", content)
    assert second_http.calls == [], "the request left after the refusal"
    assert caught.value.retry_at == _CLOCK.replace(minute=0, second=0) + timedelta(hours=1)
    used = await _value(
        ready, ctx,
        "select used from bluesky_rate_counts where bucket = 'points_hour'",
    )
    assert str(used) == "3", "a refused request was counted, or the first was not"

    # Requests are counted too, one per call, and refused in their own window.
    tight = dict(limits, **{"bluesky.api.requests_per_5_min": 1})
    request_http = _Http(body=b'{"items": [], "cursor": ""}')
    polling = _adapter(request_http, tight, ready.app)
    polled = await _account(ready, tenant, "counted-poll")
    await polling.fetch_new(ctx, polled, None)
    with pytest.raises(RateLimited) as caught:
        await polling.fetch_new(ctx, polled, None)
    assert len(request_http.calls) == 1
    assert caught.value.retry_at == _CLOCK.replace(minute=5, second=0) + timedelta(minutes=5)


def test_the_platforms_own_headers_win_when_stricter(ready: SimpleNamespace) -> None:
    run(_headers(ready))


async def _headers(ready: SimpleNamespace) -> None:
    from kazsocial_bluesky_network.ports import RateLimited

    await _bluesky_schema(ready)
    tenant = "00000000-0000-7000-8000-00000000e402"
    ctx = _ctx(tenant)
    account = await _account(ready, tenant, "headers")
    content = SimpleNamespace(text="hello", extras={})
    limits = {
        "bluesky.write.points_per_hour": 5000,
        "bluesky.write.points_per_day": 35000,
        "bluesky.api.requests_per_5_min": 3000,
    }
    reset = int(_CLOCK.timestamp()) + 120
    http = _Http(headers={
        "ratelimit-policy": "3000;w=300", "ratelimit-limit": "3000",
        "ratelimit-remaining": "0", "ratelimit-reset": str(reset),
    })
    adapter = _adapter(http, limits, ready.app)
    await adapter.reply(ctx, _permit(ctx, account), account, "note-1", content)
    assert len(http.calls) == 1
    with pytest.raises(RateLimited) as caught:
        await adapter.reply(ctx, _permit(ctx, account), account, "note-2", content)
    assert len(http.calls) == 1, "a request left while the platform said none remained"
    assert caught.value.retry_at == datetime.fromtimestamp(reset, timezone.utc)

    # A stated remaining count lowers the cap: one more fits, the next does not.
    tenant_b = "00000000-0000-7000-8000-00000000e403"
    ctx_b = _ctx(tenant_b)
    account_b = await _account(ready, tenant_b, "headers-b")
    http_b = _Http(headers={
        "ratelimit-policy": "3000;w=300", "ratelimit-remaining": "1",
    })
    adapter_b = _adapter(http_b, limits, ready.app)
    await adapter_b.reply(ctx_b, _permit(ctx_b, account_b), account_b, "note-1", content)
    await adapter_b.reply(ctx_b, _permit(ctx_b, account_b), account_b, "note-2", content)
    with pytest.raises(RateLimited):
        await adapter_b.reply(ctx_b, _permit(ctx_b, account_b), account_b, "note-3", content)
    assert len(http_b.calls) == 2


def test_a_count_or_limit_that_cannot_be_read_refuses_the_send(ready: SimpleNamespace) -> None:
    run(_unreadable(ready))


async def _unreadable(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import RefusedBeforeEffect
    from kazsocial.modules.profiles.ports import SettingRefused
    from kazsocial.modules.storage.ports import could_not_tell

    await _bluesky_schema(ready)
    tenant = "00000000-0000-7000-8000-00000000e404"
    ctx = _ctx(tenant)
    account = await _account(ready, tenant, "unreadable")
    content = SimpleNamespace(text="hello", extras={})
    good = {
        "bluesky.write.points_per_hour": 5000,
        "bluesky.write.points_per_day": 35000,
        "bluesky.api.requests_per_5_min": 3000,
    }

    class _Unreadable:
        async def transaction(self, ctx, work):
            del ctx, work
            raise RuntimeError("the counts cannot be read")

    http = _Http()
    # Nothing left, and it is not a no: the send path keeps the reply for later.
    with pytest.raises(RefusedBeforeEffect) as caught:
        await _adapter(http, good, _Unreadable()).reply(
            ctx, _permit(ctx, account), account, "note-1", content,
        )
    assert could_not_tell(caught.value)
    assert http.calls == [], "the request left without a readable count"

    class _NoLimit(_Limits):
        async def value(self, ctx, setting_id: str):
            del ctx, setting_id
            from kazsocial.kernel.i18n import Bilingual

            raise SettingRefused(
                Bilingual("It could not be read.", "تعذّرت قراءته."),
                reason="setting_unreadable",
            )

    http = _Http()
    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    adapter = BlueskyNetwork({
        "http": http, "base_url": "http://127.0.0.1", "allow_private": True,
        "database": ready.app, "settings": _NoLimit({}), "now": lambda: _CLOCK,
    })
    with pytest.raises(SettingRefused):
        await adapter.reply(ctx, _permit(ctx, account), account, "note-1", content)
    assert http.calls == [], "the request left without a readable limit"

    # A limit that is set wrongly is a refusal: trying again would not help.
    for broken in (dict(good, **{"bluesky.write.points_per_hour": "many"}), None):
        adapter = _adapter(http, broken or good, ready.app)
        if broken is None:
            adapter.config = {k: v for k, v in adapter.config.items() if k != "settings"}
        with pytest.raises(RefusedBeforeEffect) as caught:
            await adapter.reply(ctx, _permit(ctx, account), account, "note-1", content)
        assert not could_not_tell(caught.value) and http.calls == []


def test_a_sent_reply_stays_sent_when_its_headers_cannot_be_recorded(ready: SimpleNamespace) -> None:
    run(_sent_then_unrecorded(ready))


async def _sent_then_unrecorded(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.effects import Outcome

    await _bluesky_schema(ready)
    tenant = "00000000-0000-7000-8000-00000000e405"
    ctx = _ctx(tenant)
    account = await _account(ready, tenant, "unrecorded")
    http = _Http(headers={"ratelimit-remaining": "0", "ratelimit-reset": "60"})

    class _FailsAfterTheSend:
        async def transaction(self, ctx, work):
            if http.calls:
                raise RuntimeError("the database is gone")
            return await ready.app.transaction(ctx, work)

    result = await _adapter(http, {
        "bluesky.write.points_per_hour": 5000,
        "bluesky.write.points_per_day": 35000,
        "bluesky.api.requests_per_5_min": 3000,
    }, _FailsAfterTheSend()).reply(
        ctx, _permit(ctx, account), account, "note-1", SimpleNamespace(text="hello", extras={}),
    )
    assert len(http.calls) == 1 and result.outcome is Outcome.DONE


def test_the_rate_table_is_tenant_bound_with_forced_row_security(ready: SimpleNamespace) -> None:
    run(_rate_table(ready))


async def _rate_table(ready: SimpleNamespace) -> None:
    await _bluesky_schema(ready)
    row = await ready.migrator.fetch_text(
        "select relrowsecurity::text || ' ' || relforcerowsecurity::text "
        "from pg_class where relname = 'bluesky_rate_counts'"
    )
    assert row == "true true", row
    column = await ready.migrator.fetch_text(
        "select is_nullable from information_schema.columns "
        "where table_name = 'bluesky_rate_counts' and column_name = 'tenant_id'"
    )
    assert column == "NO"


# --- the message log's history ------------------------------------------------


def test_history_is_one_connections_events_newest_first_and_paged(
    ready: SimpleNamespace,
) -> None:
    run(_history(ready))


async def _history(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.ids import new_id
    from kazsocial.kernel.paging import PageRequest
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelStore
    from kazsocial.modules.channels.ports import MessageKind

    tenant = "00000000-0000-7000-8000-00000000e501"
    other = "00000000-0000-7000-8000-00000000e502"
    await _tenant(ready, tenant, "history")
    await _tenant(ready, other, "history-other")
    ctx, other_ctx = _ctx(tenant), _ctx(other)
    connection = await _connection(ready, tenant, "channel.telegram")
    second = await _connection(ready, tenant, "channel.telegram")
    elsewhere = await _connection(ready, other, "channel.telegram")
    base = datetime.now(timezone.utc).replace(microsecond=0)
    rows = (
        # tenant, connection, chat, external id, kind, body, callback, minutes ago
        (tenant, connection, "chat-1", "m1", "text", "first words", None, 3),
        (tenant, connection, "chat-1", "m2", "command", "secret command", "payload-secret", 2),
        (tenant, connection, "chat-1", "m3", "card", "card body", None, 1),
        (tenant, connection, "chat-2", "m4", "text", "another chat", None, 1),
        (tenant, second, "chat-1", "m5", "text", "another connection", None, 1),
        (other, elsewhere, "chat-1", "m6", "text", "another organisation", None, 1),
    )
    for owner, link, chat, external, kind, body, callback, ago in rows:
        await ready.migrator.execute(
            "insert into channel_messages "
            "(id, tenant_id, connection_id, direction, external_chat_id, "
            "external_message_id, kind, body, callback_data, received_at) values "
            f"('{new_id()}', '{owner}', '{link}', 'inbound', '{chat}', '{external}', "
            f"'{kind}', '{body}', {('NULL' if callback is None else repr(callback))}, "
            f"'{base - timedelta(minutes=ago)}')"
        )
    store = PostgresChannelStore({"database": ready.app})
    first = await store.history(ctx, connection, "chat-1", PageRequest(limit=2))
    assert [item.external_id for item in first.items] == ["m3", "m2"], first.items
    assert first.next_cursor == "2"
    second_page = await store.history(
        ctx, connection, "chat-1", PageRequest(cursor=first.next_cursor, limit=2),
    )
    assert [item.external_id for item in second_page.items] == ["m1"]
    assert second_page.next_cursor is None
    for item in (*first.items, *second_page.items):
        assert item.text == "", "a private text came back from the log"
        assert item.button_payload is None, "a button payload came back from the log"
        assert item.chat_id == "chat-1" and item.sender_id == ""
    assert first.items[0].kind is MessageKind.SYSTEM  # a stored kind the port has no word for
    assert first.items[1].kind is MessageKind.COMMAND
    assert second_page.items[0].received_at == base - timedelta(minutes=3)
    assert await store.history(ctx, connection, "chat-2", PageRequest()) is not None
    empty = await store.history(other_ctx, elsewhere, "chat-1", PageRequest())
    assert [item.external_id for item in empty.items] == ["m6"]
