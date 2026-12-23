"""Three small debts: the link code's declared lifetime, the counted rate limits, the message history.

Real Postgres for the stores, through ``test_start.ready``. Content is made up.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from test_start import ready, run  # noqa: F401 - ready is the fixture


def _ctx(tenant: str):
    from kazmax.kernel.context import Actor, ActorKind, Context
    from kazmax.kernel.ids import TenantId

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
    from kazmax.kernel.ids import new_id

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
    from kazmax.kernel.ids import new_id

    connection = new_id()
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, status) values "
        f"('{connection}', '{tenant}', '{kind}', '{kind}', 'disabled') on conflict (id) do nothing"
    )
    return connection


async def _setting(ready: SimpleNamespace, tenant: str, key: str, value: str) -> None:
    from kazmax.kernel.ids import new_id

    await ready.migrator.execute(
        "insert into tenant_settings (id, tenant_id, key, value) values "
        f"('{new_id()}', '{tenant}', '{key}', '{value}'::jsonb) "
        "on conflict (tenant_id, key) do update set value = excluded.value"
    )


def _slack_registries():
    """The real Slack declarations for its channel option and its link-code setting."""
    from kazmax.kernel.registry import Registered, Registries, RegistryKind
    from kazmax_slack_channel.settings import SETTINGS as SLACK_SETTINGS

    slack = next(item for item in SLACK_SETTINGS if item.id == "slack.link.code_minutes")
    return Registries((
        Registered(RegistryKind.OPTIONS, "slack.channel", "slack.channel", SimpleNamespace()),
        Registered(RegistryKind.OPTIONS, "channel.telegram", "channels", SimpleNamespace()),
        Registered(RegistryKind.SETTINGS, slack.id, "slack.channel", slack),
    ))


def test_a_link_code_follows_the_modules_declared_minutes(ready: SimpleNamespace) -> None:
    run(_code_minutes(ready))


async def _code_minutes(ready: SimpleNamespace) -> None:
    from kazmax.kernel.errors import ConfigError
    from kazmax.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazmax.modules.profiles.adapters.settings import OrganisationSettings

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
    from kazmax.modules.profiles.ports import SettingRefused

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
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[1]
        / "src" / "kazmax" / "modules" / "channels" / "adapters" / "store_postgres.py"
    ).read_text(encoding="utf-8")
    assert "slack" not in source.lower()
    assert "link.code_minutes" in source
